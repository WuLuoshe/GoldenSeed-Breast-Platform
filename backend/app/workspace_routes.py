"""Patient, screening and follow-up reads for the staff workspace."""
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, tuple_

from .auth import Actor, roles
from .contracts import FollowupOut, ImageOut
from .db import engine, uid
from .domain import fail, patient_access, record
from .breast_routes import LesionNature, ManagementStage
from .schema_v1 import ai_task, encounter, followup_plan, image, patient
from .schema_v4 import model_review
from .schema_v8 import breast_clinical_profile

router = APIRouter(prefix="/v1", tags=["staff workspace"])
Staff = Annotated[Actor, Depends(roles("screener", "clinician", "admin"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=85)]
ScreeningStatus = Literal["registered", "assessed"]
ReviewStatus = Literal["pending", "approved", "corrected", "rejected"]


class PatientSummary(BaseModel):
    id: UUID
    age: int
    sex: Literal["female", "male", "other", "unknown"]
    lesion_nature: LesionNature = "pending"
    management_stage: ManagementStage = "stage1_assessment"
    created_at: datetime


class ScreeningSummary(BaseModel):
    id: UUID
    patient_id: UUID
    captured_at: datetime
    status: ScreeningStatus
    review_status: ReviewStatus


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


class ScreeningDetail(ScreeningSummary):
    images: Page[ImageOut]


def parse_cursor(cursor):
    try:
        stamp, key = cursor.split("~", 1)
        timestamp = datetime.fromisoformat(stamp)
        if timestamp.tzinfo is not None:
            return timestamp.astimezone(timezone.utc), str(UUID(key))
    except (ValueError, OverflowError):
        pass
    fail(422, "VALIDATION_ERROR", "Invalid page cursor")


async def read_page(conn, query, timestamp, key, limit, cursor):
    if cursor is not None:
        query = query.where(tuple_(timestamp, key) < parse_cursor(cursor))
    rows = (await conn.execute(query.order_by(timestamp.desc(), key.desc()).limit(limit + 1))).mappings().all()
    items = rows[:limit]
    next_cursor = f"{items[-1][timestamp.key].isoformat()}~{items[-1][key.key]}" if len(rows) > limit else None
    return {"items": items, "next_cursor": next_cursor}


def visible_cases(actor):
    return (patient.c.is_simulated.is_(True), *patient_access(actor))


def screening_query(actor):
    latest_review = (
        select(model_review.c.decision)
        .join(ai_task, ai_task.c.id == model_review.c.task_id)
        .where(ai_task.c.encounter_id == encounter.c.id)
        .order_by(model_review.c.reviewed_at.desc(), model_review.c.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    review_status = func.coalesce(latest_review, "pending").label("review_status")
    query = (
        select(encounter.c.id, encounter.c.patient_id, encounter.c.captured_at, encounter.c.status, review_status)
        .join(patient, patient.c.id == encounter.c.patient_id)
        .where(*visible_cases(actor))
    )
    return query, review_status


@router.get("/patients", response_model=Page[PatientSummary])
async def list_patients(actor: Staff, limit: Limit = 25, cursor: Cursor = None):
    query = (
        select(
            patient.c.id,
            patient.c.age,
            patient.c.sex,
            func.coalesce(breast_clinical_profile.c.lesion_nature, "pending").label("lesion_nature"),
            func.coalesce(breast_clinical_profile.c.management_stage, "stage1_assessment").label("management_stage"),
            patient.c.created_at,
        )
        .outerjoin(breast_clinical_profile, breast_clinical_profile.c.patient_id == patient.c.id)
        .where(*visible_cases(actor))
    )
    async with engine.begin() as conn:
        page = await read_page(conn, query, patient.c.created_at, patient.c.id, limit, cursor)
        await record(conn, actor, "list_records", "patient", uid(), count=len(page["items"]))
    return page


@router.get("/screenings", response_model=Page[ScreeningSummary])
async def list_screenings(actor: Staff, patient_id: UUID | None = None, status: ScreeningStatus | None = None,
                          review_status: ReviewStatus | None = None, limit: Limit = 25, cursor: Cursor = None):
    query, decision = screening_query(actor)
    if patient_id is not None:
        query = query.where(encounter.c.patient_id == str(patient_id))
    if status is not None:
        query = query.where(encounter.c.status == status)
    if review_status is not None:
        query = query.where(decision == review_status)
    async with engine.begin() as conn:
        page = await read_page(conn, query, encounter.c.captured_at, encounter.c.id, limit, cursor)
        await record(conn, actor, "list_records", "encounter", uid(), count=len(page["items"]))
    return page


@router.get("/screenings/{sid}", response_model=ScreeningDetail)
async def screening_detail(sid: UUID, actor: Staff, limit: Limit = 25, cursor: Cursor = None):
    query, _ = screening_query(actor)
    async with engine.begin() as conn:
        screening = (await conn.execute(query.where(encounter.c.id == str(sid)))).mappings().first()
        if screening is None:
            fail(404, "NOT_FOUND", "Resource not found")
        images = await read_page(conn, select(image).where(image.c.encounter_id == str(sid)),
                                 image.c.capture_time, image.c.id, limit, cursor)
        await record(conn, actor, "view_record", "encounter", str(sid), section="screening")
    return dict(screening) | {"images": images}


@router.get("/followups", response_model=Page[FollowupOut])
async def list_followups(patient_id: UUID, actor: Staff, status: Literal["planned", "completed"] | None = None,
                         limit: Limit = 25, cursor: Cursor = None):
    query = (
        select(followup_plan).join(patient, patient.c.id == followup_plan.c.patient_id)
        .where(patient.c.id == str(patient_id), *visible_cases(actor))
    )
    if status is not None:
        query = query.where(followup_plan.c.status == status)
    async with engine.begin() as conn:
        page = await read_page(conn, query, followup_plan.c.scheduled_at, followup_plan.c.id, limit, cursor)
        await record(conn, actor, "list_records", "followup_plan", uid(), count=len(page["items"]))
    return page
