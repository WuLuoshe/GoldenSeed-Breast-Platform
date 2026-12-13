"""Serve tiles from the explicitly configured local research slide library."""

import hashlib
import logging
import os
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Response, Depends
from pydantic import Field
from sqlalchemy import select, insert, delete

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


@router.get("/slides")
def list_slides():
    return [
        {"dataset": dataset, "id": slide_id, "name": path.stem}
        for dataset in DATASETS
        for slide_id, path in slide_files(dataset)
    ]


def find_slide(dataset, slide_id):
    for candidate, path in slide_files(dataset):
        if candidate == slide_id:
            return path
    fail(404, "WSI_NOT_FOUND", "Slide is unavailable")


@router.get("/slides/{dataset}/{slide_id}")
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


@router.get("/slides/{dataset}/{slide_id}/tiles/{level}/{column}_{row}.jpg")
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


@router.get(MARKS, response_model=list[MarkOut])
async def list_marks(pid: UUID, dataset: Dataset, slide_id: str, actor: Staff):
    async with engine.connect() as conn:
        await owned_patient(conn, actor, str(pid))
        find_slide(dataset, slide_id)
        rows = (await conn.execute(mark_query(pid, slide_id))).mappings()
        return [mark_for_viewer(row, actor) for row in rows]


@router.post(MARKS, response_model=MarkOut)
async def add_mark(pid: UUID, dataset: Dataset, slide_id: str, data: Mark, actor: Staff):
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        info = slide_info(dataset, slide_id)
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


@router.delete(MARKS + "/{mark_id}")
async def delete_mark(pid: UUID, dataset: Dataset, slide_id: str, mark_id: UUID, actor: Staff):
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        find_slide(dataset, slide_id)
        query = mark_query(pid, slide_id).where(workflow_event.c.id == str(mark_id))
        saved = (await conn.execute(query.with_for_update())).mappings().first()
        if not saved:
            fail(404, "NOT_FOUND", "Mark not found")
        if not can_delete_mark(actor, saved.author_id):
            fail(403, "FORBIDDEN", "Only the author or administrator can delete a mark")
        await conn.execute(delete(workflow_event).where(workflow_event.c.id == str(mark_id)))
        await record(conn, actor, "wsi_mark_deleted", "patient", str(pid), mark_id=str(mark_id))
        return {"id": str(mark_id)}
