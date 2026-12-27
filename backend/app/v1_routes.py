"""Patient portal, stable lesion identity and append-only clinician reviews."""
import json
from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, insert, select

from . import contracts as C, v1_contracts as V
from .auth import Actor, hash_portal_password, roles
from .db import engine, now, one, reserve_sqlite_write, uid
from .domain import fail, owned_encounter, owned_image, owned_patient, record, upsert
from .http_guard import JSONInputRoute
from .schema_v1 import ai_task, encounter, image, lesion_annotation
from .schema_v4 import lesion, lesion_observation, model_review, portal_account

router = APIRouter(prefix="/v1", route_class=JSONInputRoute)
Admin = Annotated[Actor, Depends(roles("admin"))]
Patient = Annotated[Actor, Depends(roles("patient"))]
Review = Annotated[Actor, Depends(roles("clinician", "admin"))]
Staff = Annotated[Actor, Depends(roles("screener", "clinician", "admin"))]

@router.post("/patients/{pid}/portal-account", status_code=201, tags=["portal"], response_model=V.PortalAccountOut)
async def create_portal_account(pid: UUID, data: V.PortalAccountIn, actor: Admin):
    password_hash = await hash_portal_password(data.password.get_secret_value())
    row = dict(id=uid(), patient_id=str(pid), username="pt_" + uid().replace("-", "")[:28],
               password_hash=password_hash, created_at=now())
    async with engine.begin() as conn:
        person = await owned_patient(conn, actor, str(pid))
        if not person.is_simulated:
            fail(403, "FORBIDDEN", "Portal enrolment is enabled for simulated cases only")
        query = upsert(conn, portal_account).values(**row).on_conflict_do_nothing()
        if not (await conn.execute(query)).rowcount:
            fail(409, "PORTAL_ACCOUNT_EXISTS", "A portal account already exists")
        await record(conn, actor, "portal_account_created", "patient", str(pid))
    return {"patient_id": pid, "username": row["username"]}

@router.delete("/patients/{pid}/portal-account", status_code=204, tags=["portal"])
async def revoke_portal_account(pid: UUID, actor: Admin):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        result = await conn.execute(delete(portal_account).where(portal_account.c.patient_id == str(pid)))
        if result.rowcount:
            await record(conn, actor, "portal_account_revoked", "patient", str(pid))
    return Response(status_code=204)

@router.get("/patients/me", tags=["portal"], response_model=C.PatientOut)
async def patient_profile(actor: Patient):
    async with engine.begin() as conn:
        row = dict(await owned_patient(conn, actor, actor.patient_id))
        await record(conn, actor, "view_record", "patient", actor.patient_id, section="portal")
    return {key: value for key, value in row.items() if key != "owner_id"}

async def owned_lesion(conn, actor, lid):
    row = await one(conn, lesion, lesion.c.id == lid)
    if not row:
        fail(404, "NOT_FOUND", "Lesion not found")
    await owned_patient(conn, actor, row.patient_id)
    return row

@router.post("/patients/{pid}/lesions", status_code=201, tags=["lesions"], response_model=V.LesionOut)
async def create_lesion(pid: UUID, data: V.LesionIn, actor: Review):
    row = data.model_dump(mode="json") | dict(id=uid(), patient_id=str(pid), created_at=now())
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        _, person = await owned_encounter(conn, actor, row["first_encounter_id"])
        if person.id != str(pid):
            fail(409, "LESION_MISMATCH", "The encounter belongs to a different patient")
        await conn.execute(insert(lesion).values(**row))
        await record(conn, actor, "lesion_created", "lesion", row["id"])
    return row | {"observations": []}

@router.get("/lesions/{lid}", tags=["lesions"], response_model=V.LesionOut)
async def read_lesion(lid: UUID, actor: Staff):
    async with engine.begin() as conn:
        row = await owned_lesion(conn, actor, str(lid))
        sources = lesion_observation.join(
            lesion_annotation, lesion_annotation.c.id == lesion_observation.c.annotation_id
        ).join(image, image.c.id == lesion_annotation.c.image_id)
        query = (select(lesion_observation, image.c.id.label("image_id"), image.c.encounter_id)
                 .select_from(sources)
                 .where(lesion_observation.c.lesion_id == row.id)
                 .order_by(lesion_observation.c.linked_at, lesion_observation.c.annotation_id))
        observations = [dict(item) for item in (await conn.execute(query)).mappings()]
        await record(conn, actor, "view_record", "lesion", row.id)
    return dict(row) | {"observations": observations}

@router.get("/patients/{pid}/lesions", tags=["lesions"], response_model=list[V.LesionSummary])
async def list_lesions(pid: UUID, actor: Staff):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        query = select(lesion).where(lesion.c.patient_id == str(pid)).order_by(lesion.c.created_at, lesion.c.id)
        rows = [dict(row) for row in (await conn.execute(query)).mappings()]
        await record(conn, actor, "view_record", "patient", str(pid), section="lesions")
    return rows

@router.post("/lesions/{lid}/observations", status_code=201, tags=["lesions"], response_model=V.ObservationOut)
async def link_observation(lid: UUID, data: V.ObservationIn, actor: Review):
    row = dict(lesion_id=str(lid), annotation_id=str(data.annotation_id), linked_at=now())
    async with engine.begin() as conn:
        item = await owned_lesion(conn, actor, str(lid))
        annotation = await one(conn, lesion_annotation, lesion_annotation.c.id == row["annotation_id"])
        if not annotation:
            fail(404, "NOT_FOUND", "Annotation not found")
        source, _, person = await owned_image(conn, actor, annotation.image_id)
        if person.id != item.patient_id or source.anatomical_site != item.anatomical_site:
            fail(409, "LESION_MISMATCH", "The annotation must match the lesion patient and site")
        query = upsert(conn, lesion_observation).values(**row).on_conflict_do_nothing()
        context = {"image_id": source.id, "encounter_id": source.encounter_id}
        if not (await conn.execute(query)).rowcount:
            existing = await one(conn, lesion_observation, lesion_observation.c.annotation_id == row["annotation_id"])
            if existing.lesion_id == str(lid):
                return dict(existing) | context
            fail(409, "OBSERVATION_EXISTS", "The annotation is already linked to a different lesion")
        await record(conn, actor, "lesion_observation_linked", "lesion", str(lid), annotation_id=row["annotation_id"])
    return row | context

async def reviewable_task(conn, actor, tid):
    row = await one(conn, ai_task, ai_task.c.id == tid)
    if not row:
        fail(404, "NOT_FOUND", "Task not found")
    await owned_encounter(conn, actor, row.encounter_id)
    if row.status != "succeeded":
        fail(409, "TASK_NOT_REVIEWABLE", "Review requires a succeeded task")
    return row

@router.post("/tasks/{tid}/reviews", status_code=201, tags=["review"], response_model=V.ReviewOut)
async def review_task(tid: UUID, data: V.ReviewIn, actor: Review):
    row = data.model_dump(mode="json") | dict(id=uid(), task_id=str(tid), reviewer_id=actor.id)
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        task = await reviewable_task(conn, actor, str(tid))
        if data.corrected_result is not None:
            expected = {"quality_check": C.Quality, "lesion_detection": C.LesionResult,
                        "longitudinal_compare": C.Comparison}.get(task.task_type)
            if expected is None or not isinstance(data.corrected_result, expected):
                fail(422, "REVIEW_RESULT_MISMATCH", "Correction must match the task type; use triage override for triage")
            result = row["corrected_result"]
            protected = ("simulated", "baseline_image_id", "followup_image_id")
            if (any(result.get(key) != task.result.get(key) for key in protected)
                    or len(json.dumps(result, ensure_ascii=False).encode()) > 16384):
                fail(422, "REVIEW_RESULT_MISMATCH", "Correction exceeds limits or changes result provenance")
        # Screening status spans every task in this encounter. Serialize writers
        # before reading the last timestamp so a clock tie cannot reorder reviews.
        await conn.execute(select(encounter.c.id).where(encounter.c.id == task.encounter_id).with_for_update())
        latest = await conn.scalar(
            select(model_review.c.reviewed_at)
            .join(ai_task, ai_task.c.id == model_review.c.task_id)
            .where(ai_task.c.encounter_id == task.encounter_id)
            .order_by(model_review.c.reviewed_at.desc()).limit(1)
        )
        stamp = now()
        row["reviewed_at"] = latest + timedelta(microseconds=1) if latest and stamp <= latest else stamp
        await conn.execute(insert(model_review).values(**row))
        await record(conn, actor, "model_result_reviewed", "ai_task", str(tid),
                     review_id=row["id"], decision=data.decision)
    return row

@router.get("/tasks/{tid}/reviews", tags=["review"], response_model=V.ReviewHistory)
async def read_reviews(tid: UUID, actor: Review):
    async with engine.begin() as conn:
        await reviewable_task(conn, actor, str(tid))
        query = select(model_review).where(model_review.c.task_id == str(tid)).order_by(
            model_review.c.reviewed_at.desc(), model_review.c.id.desc()).limit(100)
        rows = [dict(row) for row in (await conn.execute(query)).mappings()]
        await record(conn, actor, "view_record", "ai_task", str(tid), section="reviews")
    return {"status": rows[0]["decision"] if rows else "pending", "reviews": rows}
