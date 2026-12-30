"""Serve tiles from the explicitly configured local research slide library."""

import asyncio
import hashlib
import logging
import os
import re

import httpx
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Response, Depends
from pydantic import Field
from sqlalchemy import select, insert, delete

from . import settings
from .auth import Actor, roles
from .contracts import Strict
from .db import engine, now, reserve_sqlite_write
from .domain import owned_patient, record, upsert
from .schema_v9 import workflow_event

from .domain import fail

staff = roles("screener", "clinician", "admin")
Staff = Annotated[Actor, Depends(staff)]
router = APIRouter(prefix="/v1/wsi", tags=["wsi"], dependencies=[Depends(staff)])
log = logging.getLogger(__name__)
Dataset = Literal["CAMELYON", "ACROBAT", "BCNB"]
DATASETS = ("CAMELYON", "ACROBAT", "BCNB")
EXTENSIONS = {".tif", ".tiff", ".svs", ".ndpi"}
TILE_SIZE = 254
OVERLAP = 1


def slide_files(dataset):
    root = os.getenv("WSI_DATA_DIR")
    if not root:
        return
    folder = Path(root).resolve() / dataset
    if not folder.is_dir() or folder.resolve() != folder:
        return
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() not in EXTENSIONS or not path.is_file() or path.resolve() != path:
            continue
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        identity = f"{dataset}/{path.name}:{stat.st_size}:{stat.st_mtime_ns}"
        yield hashlib.sha256(identity.encode()).hexdigest()[:32], path


@contextmanager
def open_slide(path):
    try:
        from openslide import OpenSlide, OpenSlideError
        from openslide.deepzoom import DeepZoomGenerator
    except (ImportError, OSError):
        fail(503, "WSI_READER_UNAVAILABLE", "Install the OpenSlide reader for WSI")

    try:
        with OpenSlide(path) as slide:
            yield slide, DeepZoomGenerator(slide, tile_size=TILE_SIZE, overlap=OVERLAP)
    except OpenSlideError as exc:
        log.warning("WSI read failed (%s)", type(exc).__name__)
        fail(422, "WSI_READ_ERROR", "The slide could not be read")


class SlideOut(Strict):
    dataset: Dataset
    id: str
    name: str
    extension: str


class SlideInfo(Strict):
    width: int
    height: int
    tile_size: int
    overlap: int
    max_level: int


class DeletedMark(Strict):
    id: UUID


@router.get("/slides", response_model=list[SlideOut])
def list_slides():
    return [
        {"dataset": dataset, "id": slide_id, "name": path.stem, "extension": path.suffix.lower()}
        for dataset in DATASETS
        for slide_id, path in slide_files(dataset)
    ]


def find_slide(dataset, slide_id):
    for candidate, path in slide_files(dataset):
        if candidate == slide_id:
            return path
    fail(404, "WSI_NOT_FOUND", "Slide is unavailable")


@router.get("/slides/{dataset}/{slide_id}", response_model=SlideInfo)
def slide_info(dataset: Dataset, slide_id: str):
    with open_slide(find_slide(dataset, slide_id)) as (slide, pyramid):
        width, height = slide.dimensions
        return {
            "width": width,
            "height": height,
            "tile_size": TILE_SIZE,
            "overlap": OVERLAP,
            "max_level": pyramid.level_count - 1,
        }


@router.get("/slides/{dataset}/{slide_id}/tiles/{level}/{column}_{row}.jpg", response_class=Response,
            responses={200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
def slide_tile(dataset: Dataset, slide_id: str, level: int, column: int, row: int):
    with open_slide(find_slide(dataset, slide_id)) as (_, pyramid):
        if not 0 <= level < pyramid.level_count:
            fail(404, "WSI_TILE_NOT_FOUND", "Tile is outside the slide")
        columns, rows = pyramid.level_tiles[level]
        if not (0 <= column < columns and 0 <= row < rows):
            fail(404, "WSI_TILE_NOT_FOUND", "Tile is outside the slide")
        tile = pyramid.get_tile(level, (column, row))
        output = BytesIO()
        save_options = {"icc_profile": tile.info["icc_profile"]} if "icc_profile" in tile.info else {}
        tile.save(output, "JPEG", quality=88, **save_options)
    return Response(output.getvalue(), media_type="image/jpeg")


class Mark(Strict):
    id: UUID
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class MarkOut(Mark):
    can_delete: bool


def can_delete_mark(actor: Actor, author_id: str) -> bool:
    return actor.id == author_id or actor.role == "admin"


def mark_for_viewer(row, actor: Actor) -> MarkOut:
    return MarkOut(**row.detail["box"], can_delete=can_delete_mark(actor, row.author_id))


def mark_query(pid, slide_id):
    return select(workflow_event).where(
        workflow_event.c.patient_id == str(pid),
        workflow_event.c.kind == "wsi_mark",
        workflow_event.c.detail["slide_id"].as_string() == slide_id,
    )


MARKS = "/patients/{pid}/slides/{dataset}/{slide_id}/marks"


async def check_slide_access(pid, actor, dataset, slide_id, reader):
    async with engine.connect() as conn:
        await owned_patient(conn, actor, str(pid))
    return await asyncio.to_thread(reader, dataset, slide_id)


@router.get(MARKS, response_model=list[MarkOut])
async def list_marks(pid: UUID, dataset: Dataset, slide_id: str, actor: Staff):
    await check_slide_access(pid, actor, dataset, slide_id, find_slide)
    async with engine.connect() as conn:
        await owned_patient(conn, actor, str(pid))
        rows = (await conn.execute(mark_query(pid, slide_id))).mappings()
        return [mark_for_viewer(row, actor) for row in rows]


@router.post(MARKS, response_model=MarkOut)
async def add_mark(pid: UUID, dataset: Dataset, slide_id: str, data: Mark, actor: Staff):
    info = await check_slide_access(pid, actor, dataset, slide_id, slide_info)
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        if data.x + data.width > info["width"] or data.y + data.height > info["height"]:
            fail(422, "INVALID_MARK", "Mark exceeds slide dimensions")
        box = data.model_dump(mode="json")
        detail = {"slide_id": slide_id, "dataset": dataset, "box": box,
                  "notes": f"{dataset} · ({data.x}, {data.y}) · {data.width} × {data.height} px"}
        stmt = upsert(conn, workflow_event).values(
            id=str(data.id), patient_id=str(pid), author_id=actor.id, role=actor.role,
            kind="wsi_mark", title="公开切片人工标注", created_at=now(), detail=detail,
        ).on_conflict_do_nothing(index_elements=["id"])
        await conn.execute(stmt)
        query = mark_query(pid, slide_id).where(workflow_event.c.id == str(data.id))
        saved = (await conn.execute(query)).mappings().first()
        if not saved or saved.author_id != actor.id or saved.detail != detail:
            fail(409, "MARK_CONFLICT", "Mark id is already in use")
        await record(conn, actor, "wsi_mark_added", "patient", str(pid), mark_id=str(data.id))
        return mark_for_viewer(saved, actor)


@router.delete(MARKS + "/{mark_id}", response_model=DeletedMark)
async def delete_mark(pid: UUID, dataset: Dataset, slide_id: str, mark_id: UUID, actor: Staff):
    await check_slide_access(pid, actor, dataset, slide_id, find_slide)
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        query = mark_query(pid, slide_id).where(workflow_event.c.id == str(mark_id))
        saved = (await conn.execute(query.with_for_update())).mappings().first()
        if not saved:
            fail(404, "NOT_FOUND", "Mark not found")
        if not can_delete_mark(actor, saved.author_id):
            fail(403, "FORBIDDEN", "Only the author or administrator can delete a mark")
        await conn.execute(delete(workflow_event).where(workflow_event.c.id == str(mark_id)))
        await record(conn, actor, "wsi_mark_deleted", "patient", str(pid), mark_id=str(mark_id))
        return {"id": str(mark_id)}


JobId = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
HeatmapName = Annotated[str, Field(pattern=r"^[a-f0-9]{64}\.jpg$")]
AI_JOBS = "/patients/{pid}/slides/{dataset}/{slide_id}/ai-jobs"


class AiHealth(Strict):
    available: bool
    status: Literal["ok", "disabled", "unavailable"]
    model_version: str | None = None
    detail: str | None = None


class AiProgress(Strict):
    phase: str
    scored_tiles: int = Field(ge=0)
    total_tiles: int | None = Field(default=None, ge=0)


class AiCandidate(Strict):
    rank: int = Field(gt=0)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    score: float = Field(allow_inf_nan=False)


class AiResult(Strict):
    model_version: str
    heatmap_url: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    coordinate_level: Literal[0]
    scored_tiles: int = Field(ge=0)
    seconds: float = Field(ge=0, allow_inf_nan=False)
    source: Literal["raw", "precomputed"]
    quick: list[AiCandidate]
    expanded: list[AiCandidate]
    low_fp: list[AiCandidate] | None = None
    low_fp_calibration_target: float | None = Field(default=None, allow_inf_nan=False)


class AiJob(Strict):
    job_id: JobId
    slide_id: str
    status: Literal["queued", "running", "succeeded", "failed"]
    progress: AiProgress | None = None
    result: AiResult | None = None
    error: str | None = None


async def genbio(path, slide=None):
    if not settings.GENBIO_HE_URL:
        raise ValueError("disabled")
    async with httpx.AsyncClient(base_url=settings.GENBIO_HE_URL, trust_env=False, timeout=10) as client:
        if slide is None:
            response = await client.get(path)
        else:
            response = await client.post(path, json={"slide_id": slide})
        if response.status_code == 404 and path != "/health":
            fail(404, "GENBIO_NOT_FOUND", "AI resource not found")
        return response.raise_for_status()


PROXY_ERRORS = (ValueError, httpx.HTTPError, httpx.InvalidURL)


@router.get("/ai/health", response_model=AiHealth)
async def ai_health():
    if not settings.GENBIO_HE_URL:
        return AiHealth(available=False, status="disabled", detail="AI 服务未启用")
    try:
        data = (await genbio("/health")).json()
        if isinstance(data, dict) and data.get("status") == "ok" and data.get("model_version"):
            return AiHealth(available=True, status="ok", model_version=data["model_version"])
    except PROXY_ERRORS:
        pass
    return AiHealth(available=False, status="unavailable", detail="AI 服务暂不可用")


async def ai_slide(pid, dataset, slide_id, actor):
    async with engine.connect() as conn:
        await owned_patient(conn, actor, str(pid))
    path = await asyncio.to_thread(find_slide, dataset, slide_id)
    if dataset != "CAMELYON" or path.suffix.lower() != ".tif" or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", path.stem):
        fail(422, "GENBIO_UNSUPPORTED_SLIDE", "Only CAMELYON .tif slides are supported")
    return path.stem


async def proxy_job(stem, job_id=None):
    try:
        response = (await genbio("/inference/jobs/" + job_id) if job_id
                    else await genbio("/inference/jobs", stem))
        job = AiJob.model_validate_json(response.content, strict=True)
        if job.slide_id != stem or (job_id and job.job_id != job_id):
            fail(404, "GENBIO_NOT_FOUND", "Job does not match this slide")
        if (job.status == "succeeded") != (job.result is not None):
            raise ValueError("Unexpected job result")
        if job.result:
            match = re.fullmatch(r"/inference/heatmaps/([a-f0-9]{64}\.jpg)", job.result.heatmap_url)
            if not match:
                raise ValueError("Invalid heatmap")
            job.result.heatmap_url = "/v1/wsi/ai/heatmaps/" + match[1]
        return job, response.status_code
    except PROXY_ERRORS:
        fail(503, "GENBIO_UNAVAILABLE", "AI service unavailable")


@router.post(AI_JOBS, response_model=AiJob, responses={202: {"model": AiJob}})
async def submit_ai(pid: UUID, dataset: Dataset, slide_id: str, actor: Staff, response: Response):
    stem = await ai_slide(pid, dataset, slide_id, actor)
    job, response.status_code = await proxy_job(stem)
    async with engine.begin() as conn:
        await record(conn, actor, "wsi_ai_submitted", "patient", str(pid),
                     slide_id=slide_id, dataset=dataset, job_id=job.job_id)
    return job


@router.get(AI_JOBS + "/{job_id}", response_model=AiJob)
async def poll_ai(pid: UUID, dataset: Dataset, slide_id: str, job_id: JobId, actor: Staff):
    stem = await ai_slide(pid, dataset, slide_id, actor)
    job, _ = await proxy_job(stem, job_id)
    return job


@router.get("/ai/heatmaps/{heatmap_name}", response_class=Response,
            responses={200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
async def ai_heatmap(heatmap_name: HeatmapName):
    try:
        response = await genbio("/inference/heatmaps/" + heatmap_name)
        if response.headers.get("content-type", "").split(";")[0] != "image/jpeg":
            raise ValueError("Invalid image type")
        return Response(response.content, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})
    except PROXY_ERRORS:
        fail(503, "GENBIO_UNAVAILABLE", "AI heatmap unavailable")
