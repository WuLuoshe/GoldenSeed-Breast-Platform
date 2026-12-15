"""Local, consent-gated CT import and review endpoints."""
import asyncio
import hashlib
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import insert, select

from . import settings as cfg, v1_contracts as V
from .auth import Actor, rate_limit, roles
from .ct_volume import CTInputError, map_marker, reconstruct, render_slice
from .db import engine, now, one, reserve_sqlite_write, uid
from .domain import fail, owned_encounter, record, require_image_consent, upsert
from .http_guard import JSONInputRoute
from .schema_v1 import consent
from .schema_v4 import ct_marker
from .schema_v5 import CT_IDENTITY, ct_study
from .storage import seal, storage, unseal
from .v1_routes import owned_lesion

router = APIRouter(prefix="/v1", tags=["ct"], route_class=JSONInputRoute)
Review = Annotated[Actor, Depends(roles("clinician", "admin"))]
Plane = Literal["axial", "coronal", "sagittal"]
PRIVATE_RESPONSE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}

async def get_study(conn, actor, study_id):
    await reserve_sqlite_write(conn)
    study = await one(conn, ct_study, ct_study.c.id == study_id)
    if not study:
        fail(404, "NOT_FOUND", "CT study not found")
    _, patient = await owned_encounter(conn, actor, study.encounter_id)
    await require_image_consent(conn, study.consent_id, patient.id, lock=True)
    return study, patient

@router.post("/encounters/{eid}/ct-studies", status_code=201, response_model=V.CTOut,
             openapi_extra={"requestBody": {"required": True, "content": {
                 "application/zip": {"schema": {"type": "string", "format": "binary"}}}}})
async def import_ct(eid: UUID, consent_id: UUID, request: Request, actor: Review):
    await rate_limit(actor.id, cfg.UPLOADS_PER_MIN)
    if (request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/zip"
            or request.headers.get("content-encoding", "identity") != "identity"):
        fail(415, "INVALID_MEDIA_TYPE", "Use application/zip without content encoding")
    size = request.headers.get("content-length")
    if size and (not size.isdecimal() or len(size) > 12 or int(size) > cfg.MAX_CT_BYTES):
        fail(413, "IMAGE_TOO_LARGE", "CT archive exceeds upload limit")
    async with engine.connect() as conn:
        _, patient = await owned_encounter(conn, actor, str(eid))
        if not patient.is_simulated:
            fail(403, "REAL_IMAGE_DISABLED", "Real patient intake is disabled")
        await require_image_consent(conn, str(consent_id), patient.id)
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > cfg.MAX_CT_BYTES:
            fail(413, "IMAGE_TOO_LARGE", "CT archive exceeds upload limit")
        payload.extend(chunk)
    digest = hashlib.sha256(payload).hexdigest()
    if digest not in cfg.CT_DIGESTS:
        fail(403, "CT_NOT_APPROVED", "CT archive must match an approved sample digest")
    identity = dict(encounter_id=str(eid), consent_id=str(consent_id), archive_sha256=digest)
    matches = [ct_study.c[name] == identity[name] for name in CT_IDENTITY]
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await require_image_consent(conn, str(consent_id), patient.id, lock=True)
        existing = await one(conn, ct_study, *matches)
        if existing:
            return dict(existing)
    try:
        volume, geometry = await asyncio.to_thread(reconstruct, payload)
    except CTInputError as exc:
        fail(422, "INVALID_DICOM", str(exc))

    study_id, object_id, lane = uid(), uid(), "deidentified"
    row = dict(id=study_id, **identity, geometry=geometry,
               created_at=now(), storage_key=seal(study_id, object_id, lane))
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await require_image_consent(conn, str(consent_id), patient.id, lock=True)
        query = upsert(conn, ct_study).values(**row).on_conflict_do_nothing(
            index_elements=CT_IDENTITY).returning(ct_study.c.id)
        if await conn.scalar(query) is None:
            return dict(await one(conn, ct_study, *matches))
        await record(conn, actor, "ct_reconstructed", "ct_study", study_id, consent_id=str(consent_id))
        await storage().put(lane, object_id, volume)
    return row

@router.get("/ct-studies/{sid}", response_model=V.CTOut)
async def ct_info(sid: UUID, actor: Review):
    async with engine.begin() as conn:
        study, _ = await get_study(conn, actor, str(sid))
        await record(conn, actor, "view_record", "ct_study", str(sid))
    return dict(study)

@router.get("/encounters/{eid}/ct-studies", response_model=list[V.CTOut])
async def list_studies(eid: UUID, actor: Review):
    async with engine.begin() as conn:
        _, patient = await owned_encounter(conn, actor, str(eid))
        query = select(ct_study).join(consent, consent.c.id == ct_study.c.consent_id).where(
            ct_study.c.encounter_id == str(eid), consent.c.patient_id == patient.id,
            consent.c.revoked_at.is_(None)).order_by(ct_study.c.created_at, ct_study.c.id)
        rows = [dict(row) for row in (await conn.execute(query)).mappings()]
        await record(conn, actor, "view_record", "encounter", str(eid), section="ct_studies")
    return rows

async def load_volume(study):
    lane, object_id = unseal(study.id, study.storage_key)
    return await storage().get(lane, object_id)

@router.get("/ct-studies/{sid}/volume", response_class=Response,
            responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
async def ct_volume(sid: UUID, actor: Review):
    async with engine.begin() as conn:
        study, _ = await get_study(conn, actor, str(sid))
        volume = await load_volume(study)
        await record(conn, actor, "view_image", "ct_study", str(sid), view="volume")
    return Response(volume, media_type="application/octet-stream", headers=PRIVATE_RESPONSE)

@router.get("/ct-studies/{sid}/slices/{plane}", response_class=Response,
            responses={200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}})
async def ct_slice(sid: UUID, plane: Plane, actor: Review, index: Annotated[int, Query(ge=0)],
                   center: Annotated[float, Query(ge=-10000, le=10000)] = 40,
                   width: Annotated[float, Query(ge=1, le=20000)] = 400):
    async with engine.begin() as conn:
        study, _ = await get_study(conn, actor, str(sid))
        axis = {"axial": 0, "coronal": 1, "sagittal": 2}[plane]
        if index >= study.geometry["shape_zyx"][axis]:
            fail(422, "CT_OUT_OF_BOUNDS", "Slice index is outside the reconstructed CT volume")
        volume = await load_volume(study)
        result = await asyncio.to_thread(render_slice, volume, plane, index, center, width)
        await record(conn, actor, "view_image", "ct_study", str(sid), view=plane, index=index)
    return Response(result, media_type="image/png", headers=PRIVATE_RESPONSE)

@router.post("/ct-studies/{sid}/markers", status_code=201, response_model=V.MarkerOut)
async def ct_mark(sid: UUID, data: V.MarkerIn, actor: Review):
    async with engine.begin() as conn:
        study, patient = await get_study(conn, actor, str(sid))
        lesion_id = str(data.lesion_id) if data.lesion_id else None
        if lesion_id:
            item = await owned_lesion(conn, actor, lesion_id)
            if item.patient_id != patient.id:
                fail(409, "LESION_MISMATCH", "CT marker and lesion belong to different patients")
        try:
            voxel, lps = map_marker(study.geometry, data.space, data.position)
        except CTInputError as exc:
            fail(422, "CT_OUT_OF_BOUNDS", str(exc))
        row = dict(id=uid(), study_id=str(sid), author_id=actor.id, lesion_id=lesion_id,
                   label_code=data.label_code, voxel_xyz=voxel, lps_mm=lps, created_at=now())
        await conn.execute(insert(ct_marker).values(**row))
        await record(conn, actor, "ct_marker_created", "ct_study", str(sid), marker_id=row["id"])
    return row

@router.get("/ct-studies/{sid}/markers", response_model=list[V.MarkerOut])
async def ct_markers(sid: UUID, actor: Review):
    async with engine.begin() as conn:
        await get_study(conn, actor, str(sid))
        query = select(ct_marker).where(ct_marker.c.study_id == str(sid)).order_by(
            ct_marker.c.created_at, ct_marker.c.id)
        rows = [dict(row) for row in (await conn.execute(query)).mappings()]
        await record(conn, actor, "view_record", "ct_study", str(sid), section="markers")
    return rows
