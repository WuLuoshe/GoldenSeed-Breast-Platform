"""Breast tumor clinical profile endpoints (lesion nature, stage, IHC, pCR, recurrence risk)."""
from calendar import monthrange
from datetime import datetime
from math import isfinite
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import delete, insert, select, update

from .auth import Actor, roles
from .breast_guard import (
    ConflictWarning,
    PatientGuidance,
    build_patient_guidance,
    evaluate_clinical_conflicts,
    risk_level,
)
from .contracts import FollowupOut, Strict
from .db import engine, now, one, reserve_sqlite_write, uid
from .domain import fail, owned_patient, record, upsert
from .http_guard import JSONInputRoute
from .measurements import MeasurementInput, Percent, measurement
from .schema_v1 import patient
from .schema_v10 import followup_plan
from .schema_v8 import breast_clinical_profile
from .schema_v9 import workflow_event

router = APIRouter(prefix="/v1", tags=["breast profile"], route_class=JSONInputRoute)
Staff = Annotated[Actor, Depends(roles("screener", "clinician", "admin"))]
Review = Annotated[Actor, Depends(roles("clinician", "admin"))]
Patient = Annotated[Actor, Depends(roles("patient"))]

LesionNature = Literal["pending", "benign", "malignant", "excluded"]
ManagementStage = Literal[
    "stage1_assessment",
    "stage2_benign",
    "stage2_malignant",
    "stage3_followup",
    "closed",
]
ReceptorStatus = Literal["positive", "negative", "unknown"]
Her2Status = Literal["0", "1+", "2+", "3+", "positive", "negative", "equivocal", "unknown"]
PcrResponse = Literal["not_applicable", "pending", "pCR", "non_pCR"]
RiskLevel = Literal["low", "medium", "high", "unknown"]
FOLLOWUP_INTERVALS = {
    "low": (6, 12, 24, 36, 48, 60),
    "medium": (3, 6, 9, 12, 18, 24, 36, 48, 60),
    "high": (3, 6, 9, 12, 15, 18, 24, 30, 36, 48, 60),
}


def calculate_recurrence_risk(
    er_status: ReceptorStatus | None,
    pr_status: ReceptorStatus | None,
    her2_status: Her2Status | None,
    ki67_percent: float | None,
    pcr_response: PcrResponse = "not_applicable",
) -> tuple[RiskLevel, float | None]:
    """Apply the demo branch's recurrence rules to complete receptor results."""
    if (
        er_status not in ("positive", "negative")
        or pr_status not in ("positive", "negative")
        or her2_status not in ("0", "1+", "3+", "positive", "negative")
        or ki67_percent is None or not isfinite(ki67_percent)
    ):
        return "unknown", None

    points = 0
    if er_status == "negative":
        points += 25
    if pr_status == "negative":
        points += 15
    if her2_status in ("3+", "positive"):
        points += 25
    if ki67_percent >= 30:
        points += 20
    elif ki67_percent >= 15:
        points += 10
    if pcr_response == "non_pCR":
        points += 15
    elif pcr_response == "pCR":
        points -= 10

    score = max(0, min(100, points)) / 100
    return risk_level(score), score


def template_risk(profile):
    if profile.lesion_nature != "malignant":
        return "unknown"
    return calculate_recurrence_risk(profile.er_status, profile.pr_status, profile.her2_status,
                                     profile.ki67_percent, profile.pcr_response)[0]


async def retire_templates(conn, pid, nature, risk):
    # The v10 table only accepts planned/completed. Retain cancelled schedules in event history.
    query = (select(workflow_event.c.id, workflow_event.c.detail, followup_plan.c.lesion_nature,
                    followup_plan.c.recurrence_risk_level)
             .join(followup_plan, workflow_event.c.id == followup_plan.c.id)
             .where(workflow_event.c.patient_id == pid, followup_plan.c.patient_id == pid,
                    workflow_event.c.kind == "followup_plan", followup_plan.c.status == "planned",
                    workflow_event.c.detail["source"].as_string() == "rule_template",
                    (followup_plan.c.lesion_nature != nature) | (followup_plan.c.recurrence_risk_level != risk))
             .with_for_update())
    for row in (await conn.execute(query)).mappings().all():
        detail = row.detail | {"status": "cancelled", "cancelled_at": now().isoformat(),
                               "lesion_nature": row.lesion_nature, "recurrence_risk_level": row.recurrence_risk_level}
        await conn.execute(update(workflow_event).where(workflow_event.c.id == row.id)
                           .values(kind="followup_cancelled", detail=detail))
        await conn.execute(delete(followup_plan).where(followup_plan.c.id == row.id))


class _ProfileFields(Strict):
    lesion_nature: LesionNature = "pending"
    management_stage: ManagementStage = "stage1_assessment"
    birads: Literal["0", "1", "2", "3", "4A", "4B", "4C", "5", "6"] | None = None
    er_status: ReceptorStatus | None = None
    er_percent: Percent | None = None
    pr_status: ReceptorStatus | None = None
    pr_percent: Percent | None = None
    her2_status: Her2Status | None = None
    ki67_percent: Percent | None = None
    molecular_subtype: Annotated[str, Field(min_length=1, max_length=32)] | None = None
    pcr_response: PcrResponse = "not_applicable"
    recurrence_risk_score: Annotated[float, Field(ge=0, le=1), measurement(1)] | None = None
    recurrence_risk_level: RiskLevel | None = None
    clinical_summary: Annotated[str, Field(max_length=1000)] = ""


class BreastProfileIn(_ProfileFields, MeasurementInput):
    pass


class BreastProfileOut(_ProfileFields):
    patient_id: UUID
    is_initialized: bool = True
    updated_by: UUID | None = None
    updated_at: datetime | None = None
    conflict_warnings: list[ConflictWarning] = Field(default_factory=list)
    requires_manual_review: bool = False


class PatientBreastProfileOut(BreastProfileOut):
    review_status: Literal["pending_review", "clinician_signed"] = "pending_review"
    patient_guidance: PatientGuidance


class PatientGuidanceOut(Strict):
    patient_id: UUID
    review_status: Literal["pending_review", "clinician_signed"]
    lesion_nature: LesionNature
    management_stage: ManagementStage
    patient_guidance: PatientGuidance
    updated_at: datetime | None = None


class FollowupPlanOut(FollowupOut):
    lesion_nature: LesionNature
    recurrence_risk_level: RiskLevel


def _default_profile(pid: str) -> dict:
    return {
        "patient_id": pid,
        "is_initialized": False,
        "lesion_nature": "pending",
        "management_stage": "stage1_assessment",
        "birads": None,
        "er_status": None,
        "er_percent": None,
        "pr_status": None,
        "pr_percent": None,
        "her2_status": None,
        "ki67_percent": None,
        "molecular_subtype": None,
        "pcr_response": "not_applicable",
        "recurrence_risk_score": None,
        "recurrence_risk_level": None,
        "clinical_summary": "",
        "updated_by": None,
        "updated_at": None,
        "conflict_warnings": [],
        "requires_manual_review": False,
    }


def _with_conflicts(payload: dict) -> dict:
    warnings, requires_review = evaluate_clinical_conflicts(payload)
    return payload | {
        "conflict_warnings": warnings,
        "requires_manual_review": requires_review,
    }


def _build_patient_view(pid: str, row: dict | None) -> dict:
    """Mask unreviewed drafts and attach plain-language dual-pathway guidance."""
    if not row:
        base = _default_profile(pid)
        return base | {
            "review_status": "pending_review",
            "patient_guidance": build_patient_guidance(base, is_initialized=False, has_conflicts=False),
        }
    warnings, has_conflicts = evaluate_clinical_conflicts(row)
    critical = any(w.severity == "critical" for w in warnings)
    return row | {
        "is_initialized": True,
        "conflict_warnings": [],
        "requires_manual_review": critical,
        "review_status": "pending_review" if critical else "clinician_signed",
        "patient_guidance": build_patient_guidance(
            row, is_initialized=True, has_conflicts=has_conflicts, critical=critical),
    }


async def profile_with_birads(conn, pid: str):
    # The profile and its signed review snapshot share one write timestamp.
    profile = breast_clinical_profile
    event = workflow_event.c
    birads = select(event.detail["clinical_profile"]["birads"].as_string()).where(
        event.patient_id == profile.c.patient_id, event.kind == "review",
        event.created_at == profile.c.updated_at, event.author_id == profile.c.updated_by,
        event.detail["clinical_profile"]["lesion_nature"].as_string().is_not(None),
    ).limit(1).scalar_subquery()
    query = select(profile, birads.label("birads")).where(profile.c.patient_id == pid)
    return (await conn.execute(query)).mappings().first()


@router.get("/patients/me/breast-profile", response_model=PatientBreastProfileOut)
async def read_my_breast_profile(actor: Patient):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, actor.patient_id)
        row = await profile_with_birads(conn, actor.patient_id)
        await record(conn, actor, "view_record", "breast_clinical_profile", actor.patient_id)
    return _build_patient_view(actor.patient_id, dict(row) if row else None)


@router.get("/patients/me/breast-guidance", response_model=PatientGuidanceOut)
async def read_my_breast_guidance(actor: Patient):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, actor.patient_id)
        row = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == actor.patient_id)
        await record(conn, actor, "view_record", "breast_clinical_guidance", actor.patient_id)
    view = _build_patient_view(actor.patient_id, dict(row) if row else None)
    return {
        "patient_id": view["patient_id"],
        "review_status": view["review_status"],
        "lesion_nature": view["lesion_nature"],
        "management_stage": view["management_stage"],
        "patient_guidance": view["patient_guidance"],
        "updated_at": view["updated_at"],
    }


@router.get("/patients/{pid}/breast-profile", response_model=BreastProfileOut)
async def read_breast_profile(pid: UUID, actor: Staff):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        row = await profile_with_birads(conn, str(pid))
        await record(conn, actor, "view_record", "breast_clinical_profile", str(pid))
    if not row:
        return _default_profile(str(pid))
    return _with_conflicts(dict(row) | {"is_initialized": True})


@router.put("/patients/{pid}/breast-profile", response_model=BreastProfileOut)
async def upsert_breast_profile(pid: UUID, data: BreastProfileIn, actor: Review):
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        await conn.execute(select(patient.c.id).where(patient.c.id == str(pid)).with_for_update())
        if "birads" not in data.model_fields_set:
            previous = await profile_with_birads(conn, str(pid))
            if previous:
                data = data.model_copy(update={"birads": previous.birads})
        values = data.model_dump(exclude={"birads"}) | {
            "patient_id": str(pid),
            "updated_by": actor.id,
            "updated_at": now(),
        }
        update_fields = {k: v for k, v in values.items() if k != "patient_id"}
        stmt = (
            upsert(conn, breast_clinical_profile)
            .values(**values)
            .on_conflict_do_update(index_elements=["patient_id"], set_=update_fields)
        )
        await conn.execute(stmt)
        await retire_templates(conn, str(pid), data.lesion_nature, template_risk(data))
        await conn.execute(insert(workflow_event).values(
            id=uid(), patient_id=str(pid), author_id=actor.id, role=actor.role,
            kind='review', title='医生复核临床档案', created_at=values["updated_at"],
            detail={'notes': data.clinical_summary, 'lesion_nature': data.lesion_nature,
                    'management_stage': data.management_stage,
                    'clinical_profile': data.model_dump(mode='json')}))
        await record(
            conn,
            actor,
            "breast_profile_upserted",
            "breast_clinical_profile",
            str(pid),
            lesion_nature=data.lesion_nature,
            management_stage=data.management_stage,
        )
    return _with_conflicts(values | {"birads": data.birads, "is_initialized": True})


def add_months(start: datetime, months: int) -> datetime:
    years, month = divmod(start.month - 1 + months, 12)
    year = start.year + years
    day = min(start.day, monthrange(year, month + 1)[1])
    return start.replace(year=year, month=month + 1, day=day)


@router.post("/patients/{pid}/followup-plans/generate", status_code=201, response_model=list[FollowupPlanOut])
async def generate_patient_followup(pid: UUID, actor: Review):
    patient_id = str(pid)
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, patient_id)
        await conn.execute(select(patient.c.id).where(patient.c.id == patient_id).with_for_update())
        profile = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == patient_id)
        if profile is None:
            fail(404, "PROFILE_NOT_FOUND", "Breast clinical profile not initialized for this patient")
        nature = profile.lesion_nature
        if nature not in ("benign", "malignant"):
            fail(409, "NOT_READY", "Confirm the lesion nature before generating a plan")

        risk_level = template_risk(profile)
        if nature == "malignant" and risk_level == "unknown":
            fail(409, "NOT_READY", "Confirm receptor and Ki-67 results or enter a follow-up plan manually")

        await retire_templates(conn, patient_id, nature, risk_level)
        # A retry for the same clinical category returns the existing schedule.
        generated = (
            select(followup_plan)
            .join(workflow_event, workflow_event.c.id == followup_plan.c.id)
            .where(
                followup_plan.c.patient_id == patient_id,
                followup_plan.c.status == "planned",
                followup_plan.c.lesion_nature == nature,
                followup_plan.c.recurrence_risk_level == risk_level,
                workflow_event.c.detail["source"].as_string() == "rule_template",
            )
            .order_by(followup_plan.c.scheduled_at, followup_plan.c.id)
        )
        existing = (await conn.execute(generated)).mappings().all()
        if existing:
            return existing

        intervals = (12, 24, 36) if nature == "benign" else FOLLOWUP_INTERVALS[risk_level]
        followup_type = "surveillance" if nature == "benign" else "post_treatment"
        created = now()
        plans = []
        events = []
        for months in intervals:
            plan_id = uid()
            scheduled_at = add_months(created, months)
            title = f"演示随访计划 · 第 {months} 月"
            summary = "规则模板生成的仿真随访记录"
            plans.append({
                "id": plan_id, "patient_id": patient_id, "source_encounter_id": None,
                "assessment_id": None, "followup_type": followup_type, "scheduled_at": scheduled_at,
                "completed_at": None, "status": "planned", "summary": summary,
                "lesion_nature": nature, "recurrence_risk_level": risk_level,
            })
            events.append({
                "id": plan_id, "patient_id": patient_id, "author_id": actor.id, "role": actor.role,
                "kind": "followup_plan", "title": title, "created_at": created,
                "detail": {"notes": summary, "date": scheduled_at.isoformat(), "source": "rule_template"},
            })
        await conn.execute(insert(followup_plan), plans)
        await conn.execute(insert(workflow_event), events)
        await record(
            conn, actor, "followup_plan_generated", "followup_plan", patient_id,
            lesion_nature=nature, recurrence_risk_level=risk_level, plan_count=len(plans),
        )
    return plans


@router.get("/patients/{pid}/followup-plans", response_model=list[FollowupPlanOut])
async def list_patient_followup(pid: UUID, actor: Staff):
    patient_id = str(pid)
    async with engine.begin() as conn:
        await owned_patient(conn, actor, patient_id)
        query = (
            select(followup_plan)
            .where(followup_plan.c.patient_id == patient_id)
            .order_by(followup_plan.c.scheduled_at, followup_plan.c.id)
        )
        rows = (await conn.execute(query)).mappings().all()
        await record(conn, actor, "list_followup_plans", "followup_plan", patient_id)
    return rows
