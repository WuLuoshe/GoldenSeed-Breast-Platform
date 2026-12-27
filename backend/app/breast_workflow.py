"""Local demo enrolment and authenticated patient/staff workflow persistence."""
import base64
import hashlib
from io import BytesIO
import re
import os
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid5
from fastapi import APIRouter, Depends, Request, Response
from PIL import Image
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import JSON, func, insert, select, type_coerce, update
from .auth import Actor, issue_token, login, principal, rate_limit_login, roles, STAFF_PASSWORDS
from .contracts import PatientOut, Strict, Timeline
from .breast_rules import extract, infer_stage, infer_subtype
from .db import aware, engine, now, one, reserve_sqlite_write, uid
from .domain import fail, owned_patient, patient_access, record
from .http_guard import JSONInputRoute
from .schema_v1 import patient
from .schema_v4 import portal_account
from .schema_v10 import followup_plan
from .schema_v8 import breast_clinical_profile
from .schema_v9 import workflow_event
from .breast_routes import (BreastProfileOut, PatientBreastProfileOut, add_months, profile_with_birads,
                            _build_patient_view, _default_profile, _with_conflicts)

router = APIRouter(prefix='/v1', tags=['breast workflow'], route_class=JSONInputRoute)
Current = Annotated[Actor, Depends(principal)]


def workflow_profile(actor: Actor, patient_id: str, row) -> dict:
    if actor.role == 'patient':
        return _build_patient_view(patient_id, dict(row) if row else None)
    return _with_conflicts(dict(row) | {'is_initialized': True}) if row else _default_profile(patient_id)


class ReportText(Strict):
    text: Annotated[str, Field(min_length=1, max_length=20000)]


ReportValue = Annotated[str, Field(max_length=200)]


class ReportFields(Strict):
    er: ReportValue | None
    er_percent_raw: ReportValue | None
    pr: ReportValue | None
    pr_percent_raw: ReportValue | None
    her2: ReportValue | None
    ki67_raw: ReportValue | None
    report_molecular_subtype: ReportValue | None
    derived_subtype: ReportValue
    subtype_reason: ReportValue
    subtype_source: ReportValue
    pathology_type: ReportValue | None
    histologic_grade: ReportValue | None
    tnm_t: ReportValue | None
    tnm_n: ReportValue | None
    tnm_m: ReportValue | None
    clinical_stage: ReportValue
    evidence: dict[ReportValue, ReportValue] = Field(max_length=10)


class WorkflowIdentity(Strict):
    role: str
    patient_id: UUID | None
    demo: bool


class WorkflowCapabilities(Strict):
    local_demo: bool
    admin_demo: bool


class DemoSession(WorkflowIdentity):
    access_token: str
    patient_id: UUID


class AdminDemoSession(WorkflowIdentity):
    access_token: str
    patient_id: UUID | None = None


class WorkflowPatient(Strict):
    id: UUID
    age: int
    sex: str
    profile: PatientBreastProfileOut | BreastProfileOut


@router.post("/workflow/report-fields", response_model=ReportFields)
async def preview_report_fields(data: ReportText, actor: Current):
    if actor.role not in {"clinician", "admin", "screener"}:
        fail(403, "FORBIDDEN", "Staff access required")
    try:
        fields = extract(data.text)
    except (ValueError, OverflowError):
        fail(422, "VALIDATION_ERROR", "Invalid report value")
    subtype, source, reason = infer_subtype(fields)
    evidence = {}
    for key, label in (("er", "ER"), ("pr", "PR"), ("her2", "HER2"),
                       ("ki67", "Ki-?67"), ("report_molecular_subtype", "分子分型"),
                       ("histologic_grade", "组织学分级")):
        match = re.search(rf"(?<![A-Za-z]){label}\s*[:：][^，,；;\r\n]{{1,80}}", data.text)
        if match:
            evidence[key] = match.group()[:200]
    result = {key: fields.get(key) for key in (
        "er", "er_percent_raw", "pr", "pr_percent_raw", "her2", "ki67_raw",
        "report_molecular_subtype", "pathology_type", "histologic_grade", "tnm_t", "tnm_n", "tnm_m"
    )}
    if any(value and len(value) > 200 for value in result.values()):
        fail(422, "VALIDATION_ERROR", "Report field too long")
    return dict(result, derived_subtype=subtype, subtype_source=source, subtype_reason=reason,
                clinical_stage=infer_stage(fields)[0], evidence=evidence)


class DemoIn(Strict):
    role: Literal['patient', 'clinician', 'screener']
    scenario: Literal['benign', 'malignant'] = 'benign'


class AdminDemoIn(Strict):
    role: Literal['patient', 'clinician', 'screener']
    scenario: Literal['benign', 'malignant'] = 'benign'
    patient_id: UUID | None = None


Admin = Annotated[Actor, Depends(roles('admin'))]


def _demo_cases_path() -> Path:
    for parent_index in (2, 1):
        candidate = Path(__file__).resolve().parents[parent_index] / 'docs' / 'demo-cases-breast-v1.json'
        if candidate.is_file():
            return candidate
    fail(409, 'NOT_READY', 'Demo case template file is missing')


async def _find_demo_patient(conn, scenario: Literal['benign', 'malignant']):
    templates = json.loads(_demo_cases_path().read_text(encoding='utf-8'))['cases']
    template = next(item['patient'] for item in templates if item['breast_profile']['lesion_nature'] == scenario)
    query = select(patient).where(patient.c.is_simulated.is_(True), patient.c.age == template['age'],
                                  patient.c.sex == template['sex']).order_by(patient.c.created_at, patient.c.id)
    people = (await conn.execute(query)).mappings().all()
    return next((item for item in people if item.risk_factors == template['risk_factors']), None)


@router.get('/workflow/capabilities', response_model=WorkflowCapabilities)
async def workflow_capabilities(request: Request):
    host = request.client.host if request.client else ''
    local_demo = os.getenv('LOCAL_WORKFLOW_DEMO') == '1' and host in {'127.0.0.1', '::1'}
    return {'local_demo': local_demo, 'admin_demo': True}


@router.post('/demo-session', response_model=DemoSession)
async def demo_session(data: DemoIn, request: Request):
    if os.getenv('LOCAL_WORKFLOW_DEMO') != '1' or request.client.host not in {'127.0.0.1', '::1'}:
        fail(403, 'FORBIDDEN', 'Local workflow demo is disabled')
    origin = request.headers.get('origin')
    if origin and origin not in {'http://127.0.0.1:5173', 'http://localhost:5173', 'http://127.0.0.1:4173'}:
        fail(403, 'FORBIDDEN', 'Origin is not permitted')
    await rate_limit_login(request.client.host)
    async with engine.begin() as conn:
        person = await _find_demo_patient(conn, data.scenario)
        if not person:
            fail(409, 'NOT_READY', 'Run the breast demo seed command first')
        if data.role == 'patient':
            existing = await one(conn, portal_account, portal_account.c.patient_id == person.id)
            if not existing:
                fail(409, 'NOT_READY', 'Create the patient portal account first')
            token = issue_token(existing.username, {})
        else:
            token = await login(data.role, STAFF_PASSWORDS[data.role])
    return {'access_token': token, 'role': data.role, 'patient_id': person.id, 'demo': True}


@router.post('/admin/demo-impersonate', response_model=AdminDemoSession)
async def admin_demo_impersonate(data: AdminDemoIn, actor: Admin):
    async with engine.begin() as conn:
        person_id = None
        if data.role == 'patient':
            if data.patient_id:
                person = await owned_patient(conn, actor, str(data.patient_id))
            else:
                person = await _find_demo_patient(conn, data.scenario)
            if not person:
                fail(409, 'NOT_READY', 'Run the breast demo seed command first')
            existing = await one(conn, portal_account, portal_account.c.patient_id == person.id)
            if not existing:
                fail(409, 'NOT_READY', 'Create the patient portal account first')
            token = issue_token(existing.username, {})
            person_id = person.id
        else:
            person = await _find_demo_patient(conn, data.scenario)
            person_id = person.id if person else None
            token = await login(data.role, STAFF_PASSWORDS[data.role])
        await record(conn, actor, 'admin_demo_impersonate', 'actor', str(person_id or actor.id),
                     target_role=data.role, scenario=data.scenario)
    return {'access_token': token, 'role': data.role, 'patient_id': person_id, 'demo': True}

@router.get('/workflow/me', response_model=WorkflowIdentity)
async def me(actor: Current):
    return {'role': actor.role, 'patient_id': actor.patient_id, 'demo': os.getenv('LOCAL_WORKFLOW_DEMO') == '1'}

@router.get('/workflow/patients', response_model=list[WorkflowPatient])
async def patients(actor: Current):
    async with engine.begin() as conn:
        rows = (await conn.execute(select(patient).where(patient.c.is_simulated.is_(True), *patient_access(actor)).order_by(patient.c.created_at, patient.c.id))).mappings().all()
        result = []
        for person in rows:
            profile = await profile_with_birads(conn, person.id)
            result.append({'id': person.id, 'age': person.age, 'sex': person.sex,
                'profile': workflow_profile(actor, person.id, profile)})
        return result

class EventDetailOut(BaseModel, extra="allow"):
    filename: str | None = None
    mime: str | None = None
    size_bytes: int | None = None
    download_id: UUID | None = None


class EventOut(Strict):
    id: UUID
    patient_id: UUID
    author_id: str
    role: str
    kind: str
    title: str
    created_at: datetime
    detail: EventDetailOut


class WorkflowOut(Strict):
    patient: PatientOut
    profile: PatientBreastProfileOut | BreastProfileOut
    events: list[EventOut]
    timeline: Timeline


def event_metadata(dialect):
    columns = workflow_event.c
    detail = columns.detail
    if dialect == "postgresql":
        metadata = detail.op("-")("content")
    else:
        metadata = func.json_remove(detail, "$.content")
    # Historical records have no byte count. Return only scalar lengths and metadata.
    content = detail["content"].as_string()
    unpadded = func.length(func.rtrim(content, "="))
    return select(*(c for c in columns if c.key != "detail"),
                  type_coerce(metadata, JSON).label("detail"),
                  unpadded.label("attachment_chars"))


def public_event(event):
    event = dict(event)
    chars = event.pop("attachment_chars", None)
    detail = dict(event["detail"])
    detail.pop("request", None)
    content = detail.pop("content", None)
    if content:
        chars = len(content.rstrip("="))
    if chars:
        detail.update(size_bytes=chars * 3 // 4, download_id=event["id"])
    return dict(event) | {"detail": detail}


@router.get('/workflow/patients/{pid}', response_model=WorkflowOut, response_model_exclude_unset=True)
async def detail(pid: UUID, actor: Current):
    from .main import read_timeline
    async with engine.begin() as conn:
        person = await owned_patient(conn, actor, str(pid))
        profile = await profile_with_birads(conn, str(pid))
        events = (await conn.execute(event_metadata(conn.dialect.name)
            .where(workflow_event.c.patient_id == str(pid))
            .order_by(workflow_event.c.created_at, workflow_event.c.id))).mappings().all()
        timeline = await read_timeline(conn, person)
        await record(conn, actor, 'view_record', 'patient', str(pid), section='breast_workflow')
        return {'patient': {key: value for key, value in dict(person).items() if key != 'owner_id'},
            'profile': workflow_profile(actor, str(pid), profile),
            'events': [public_event(event) for event in events], 'timeline': timeline}

# Calendar intervals are anchored to the first scheduled day, including month ends.
INTERVALS = {"daily": 0, "monthly": 1, "quarterly": 3, "half_year": 6, "yearly": 12, "once": None}


class PlanTask(Strict):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    frequency: Literal["daily", "monthly", "quarterly", "half_year", "yearly", "once"]


def utc_date(value):
    try:
        return aware(value).astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ValueError("Date outside the supported UTC range") from exc


async def save_plan(conn, item, profile):
    detail = item["detail"]
    nature = profile.lesion_nature if profile else "pending"
    followup_type = {"benign": "surveillance", "malignant": "post_treatment"}.get(nature, "recall")
    try:
        scheduled = utc_date(datetime.fromisoformat(detail["date"]))
    except (ValueError, OverflowError):
        fail(422, "VALIDATION_ERROR", "Date outside the supported UTC range")
    await conn.execute(insert(followup_plan).values(
        id=item["id"], patient_id=item["patient_id"], followup_type=followup_type,
        scheduled_at=scheduled, status="planned", summary=(detail["notes"] or item["title"])[:500],
        lesion_nature=nature, recurrence_risk_level=(profile.recurrence_risk_level or "unknown") if profile else "unknown",
    ))
    await conn.execute(insert(workflow_event).values(**item))


async def schedule_next(conn, plan, profile):
    detail = plan.detail
    months = INTERVALS.get(detail.get("frequency"))
    if months is None or not profile or profile.lesion_nature != detail.get("nature"):
        return
    period = detail["period"] + 1
    if months == 3 and period >= 8:
        return
    try:
        start = datetime.fromisoformat(detail["first_date"])
        date = add_months(start, months * period) if months else start + timedelta(days=period)
    except (ValueError, OverflowError):
        fail(422, "VALIDATION_ERROR", "Next date is outside the supported range")
    detail = {k: v for k, v in detail.items() if k != "request"}
    await save_plan(conn, {
        "id": str(uuid5(UUID(plan.id), "next")), "patient_id": plan.patient_id,
        "author_id": plan.author_id, "role": plan.role, "kind": "followup_plan",
        "title": plan.title, "created_at": now(),
        "detail": detail | {"date": date.isoformat(), "period": period},
    }, profile)


class EventIn(Strict):
    tasks: Annotated[list[PlanTask], Field(max_length=8)] = Field(default_factory=list)
    request_id: UUID | None = None
    kind: Literal['symptom', 'document', 'treatment', 'followup_plan', 'feedback', 'review', 'message', 'appointment', 'appointment_cancel', 'task_complete']
    title: Annotated[str, Field(min_length=1, max_length=120)]
    notes: Annotated[str, Field(max_length=2000)] = ''
    date: datetime | None = None
    pain: Annotated[int, Field(strict=True, ge=0, le=10)] | None = None
    related_id: UUID | None = None
    filename: Annotated[str, Field(max_length=120)] = ''
    mime: Literal['image/png', 'image/jpeg', 'application/pdf'] | None = None
    content: Annotated[str, Field(max_length=720000)] = ''

    @field_validator("date")
    @classmethod
    def valid_utc_date(cls, value: datetime | None):
        if value is not None:
            utc_date(value)
        return value


MAX_ATTACHMENT_PIXELS = 16_000_000


def valid_attachment(binary: bytes, mime: str | None) -> bool:
    if mime == "application/pdf":
        # Check the final cross-reference offset, including PDF 1.5+ xref streams.
        if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", binary):
            return False
        end = re.search(rb"startxref\s+([0-9]{1,10})\s+%%EOF\s*\Z", binary)
        if not end or not re.search(rb"\b\d{1,10}\s+\d{1,5}\s+obj\b", binary) or b"endobj" not in binary:
            return False
        xref = binary[int(end[1]):end.start()]
        if xref.startswith(b"xref"):
            return bool(re.match(rb"xref\s+\d+\s+\d+\s+\d{10}\s+\d{5}\s+[fn]\b", xref)
                        and re.search(rb"\btrailer\s*<<", xref) and b">>" in xref)
        return bool(re.match(rb"\d+\s+\d+\s+obj\s*<<", xref)
                    and re.search(rb"/Type\s*/XRef\b", xref) and b"endstream" in xref)

    fmt = {"image/png": "PNG", "image/jpeg": "JPEG"}.get(mime)
    if not fmt or (fmt == "PNG" and not binary.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")):
        return False
    try:
        with Image.open(BytesIO(binary), formats=[fmt]) as image:
            if image.width * image.height > MAX_ATTACHMENT_PIXELS or getattr(image, "is_animated", False):
                return False
            image.verify()
        with Image.open(BytesIO(binary), formats=[fmt]) as image:
            image.load()
        return True
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return False


@router.post('/workflow/patients/{pid}/events', status_code=201, response_model=EventOut,
             response_model_exclude_unset=True)
async def create_event(pid: UUID, data: EventIn, actor: Current):
    physician = {'treatment', 'followup_plan', 'review', 'task_complete'}
    if data.kind in physician and actor.role not in {'clinician', 'admin'}:
        fail(403, 'FORBIDDEN', 'Only authorized doctors can maintain clinical plans')
    if data.kind in {"task_complete", "appointment_cancel"} and not data.related_id:
        fail(422, "VALIDATION_ERROR", "A related event is required")
    if data.kind == "appointment" and not data.date:
        fail(422, "VALIDATION_ERROR", "An appointment date is required")
    if data.tasks and (data.kind != "followup_plan" or not data.request_id):
        fail(422, "VALIDATION_ERROR", "Invalid follow-up request")
    if data.kind == 'document' and not data.content:
        fail(422, 'VALIDATION_ERROR', 'Please attach a report or image')
    if data.content:
        try:
            binary = base64.b64decode(data.content, validate=True)
        except ValueError:
            fail(422, 'INVALID_IMAGE', 'Invalid file encoding')
        if len(binary) > 512 * 1024 or not valid_attachment(binary, data.mime):
            fail(422, 'INVALID_IMAGE', 'File must be a matching PNG, JPEG or PDF, up to 512 KB')
    async with engine.begin() as conn:
        await reserve_sqlite_write(conn)
        await owned_patient(conn, actor, str(pid))
        await conn.execute(select(patient.c.id).where(patient.c.id == str(pid)).with_for_update())
        related = None
        if data.related_id:
            related = await one(conn, workflow_event, workflow_event.c.id == str(data.related_id), workflow_event.c.patient_id == str(pid))
            if not related:
                fail(404, 'NOT_FOUND', 'Related record not accessible')
            expected = {'appointment_cancel': 'appointment', 'feedback': 'followup_plan', 'task_complete': 'feedback'}
            if data.kind in expected and related.kind != expected[data.kind]:
                fail(409, 'NOT_READY', 'Related event type does not match')
        if data.kind == "appointment_cancel":
            previous = await one(conn, workflow_event, workflow_event.c.patient_id == str(pid),
                workflow_event.c.kind == data.kind, workflow_event.c.detail["related_id"].as_string() == related.id)
            if previous:
                if (data.request_id and previous.author_id == actor.id
                        and previous.detail.get("request_id") == str(data.request_id)
                        and previous.title == data.title.strip()
                        and previous.detail == data.model_dump(mode="json", exclude={"kind", "title", "tasks"})):
                    return public_event(previous)
                fail(409, "NOT_READY", "Appointment already cancelled")
        if data.kind == 'followup_plan' and not data.date:
            fail(422, 'VALIDATION_ERROR', 'A follow-up date is required')
        item = {'id': uid(), 'patient_id': str(pid), 'author_id': actor.id, 'role': actor.role,
            'kind': data.kind, 'title': data.title.strip(), 'detail': data.model_dump(mode='json', exclude={'kind', 'title', 'tasks', 'request_id'}), 'created_at': now()}
        if not item['title']:
            fail(422, 'VALIDATION_ERROR', 'A title is required')
        # The patient row is locked above. Resolve retries before one-time
        # transitions (feedback, task completion) can advance the schedule.
        if data.request_id:
            event_id = str(uuid5(data.request_id, f"event:{pid}:{actor.id}"))
            first_id = str(uuid5(data.request_id, f"{pid}:{actor.id}:0"))
            # Older cancellations used random IDs. Exact cancellation retries
            # already returned above, so any remaining match is a conflict.
            columns = workflow_event.c
            conflict = await conn.scalar(select(columns.id).where(
                columns.patient_id == str(pid), columns.author_id == actor.id,
                (columns.id == (event_id if data.tasks else first_id)) |
                ((columns.kind == "appointment_cancel") &
                 (columns.detail["request_id"].as_string() == str(data.request_id))),
            ).limit(1))
            if conflict:
                fail(409, "NOT_READY", "Request id already used for another event")
        if data.request_id and not data.tasks:
            item["id"] = event_id
            previous = await one(conn, workflow_event, workflow_event.c.id == event_id)
            if previous:
                if (previous.patient_id != str(pid) or previous.author_id != actor.id
                        or previous.kind != item["kind"] or previous.title != item["title"]
                        or previous.detail != item["detail"]):
                    fail(409, "NOT_READY", "Request id already used for another event")
                return public_event(previous)
        if data.kind == "task_complete":
            previous = await one(conn, workflow_event, workflow_event.c.patient_id == str(pid),
                workflow_event.c.kind == "task_complete", workflow_event.c.detail["related_id"].as_string() == related.id)
            if previous:
                fail(409, "NOT_READY", "Feedback already reviewed")
        if data.kind == "followup_plan":
            profile = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == str(pid))
            if not profile or profile.lesion_nature not in {"benign", "malignant"}:
                fail(409, "NOT_READY", "Confirm the lesion nature first")
            if data.tasks:
                if len({task.title for task in data.tasks}) != len(data.tasks):
                    fail(422, "VALIDATION_ERROR", "Duplicate follow-up task")
                # Task titles replace the envelope title. Keep the original offset for recurrence.
                payload = item["detail"] | data.model_dump(mode="json", include={"tasks"})
                digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                previous = await one(conn, workflow_event, workflow_event.c.id == first_id)
                if previous:
                    if previous.kind != "followup_plan":
                        fail(409, "NOT_READY", "Follow-up plan is no longer active")
                    saved = previous.detail.get("request")
                    if isinstance(saved, dict):  # Legacy requests stored only tasks, date and notes.
                        matches = all(saved.get(k, previous.detail.get(k)) == v for k, v in payload.items())
                    else:
                        matches = saved == digest
                    if not matches:
                        fail(409, "NOT_READY", "Request id already used for different tasks")
                    return public_event(previous)
                for index, task in enumerate(data.tasks):
                    task_item = item | {
                        "id": str(uuid5(data.request_id, f"{pid}:{actor.id}:{index}")),
                        "title": task.title,
                        "detail": item["detail"] | {"frequency": task.frequency, "period": 0,
                            "first_date": item["detail"]["date"], "nature": profile.lesion_nature},
                    }
                    if index == 0:
                        task_item["detail"]["request"] = digest
                    await save_plan(conn, task_item, profile)
                    if index == 0:
                        first = task_item
                item = first
            else:
                await save_plan(conn, item, profile)
        else:
            if data.kind == "appointment_cancel" and data.request_id:
                item["detail"]["request_id"] = str(data.request_id)
            if data.kind == "feedback" and related:
                active = await one(conn, followup_plan, followup_plan.c.id == related.id,
                    followup_plan.c.patient_id == str(pid), followup_plan.c.status == "planned")
                if not active:
                    fail(409, "NOT_READY", "Follow-up plan is no longer active")
                previous = await one(conn, workflow_event, workflow_event.c.patient_id == str(pid),
                    workflow_event.c.kind == "feedback", workflow_event.c.detail["related_id"].as_string() == related.id)
                if previous:
                    fail(409, "NOT_READY", "Task already checked in")
                profile = await one(conn, breast_clinical_profile, breast_clinical_profile.c.patient_id == str(pid))
                if not profile or active.lesion_nature != profile.lesion_nature:
                    fail(409, "NOT_READY", "Follow-up plan no longer matches the clinical profile")
                await schedule_next(conn, related, profile)
            await conn.execute(insert(workflow_event).values(**item))
        if data.kind == 'task_complete' and related and related.detail.get('related_id'):
            result = await conn.execute(update(followup_plan).where(
                followup_plan.c.id == related.detail['related_id'],
                followup_plan.c.patient_id == str(pid),
                followup_plan.c.status == 'planned',
            ).values(status='completed', completed_at=item['created_at']))
            if not result.rowcount:
                fail(409, "NOT_READY", "Follow-up plan is no longer active")
        await record(conn, actor, 'breast_workflow_event', 'patient', str(pid), event_id=item['id'], event_kind=data.kind)
        return public_event(item)

@router.get('/workflow/patients/{pid}/files/{event_id}', response_class=Response,
            responses={200: {"content": {mime: {"schema": {"type": "string", "format": "binary"}}
                                         for mime in ("image/png", "image/jpeg", "application/pdf")}}})
async def download(pid: UUID, event_id: UUID, actor: Current):
    async with engine.begin() as conn:
        await owned_patient(conn, actor, str(pid))
        event = await one(conn, workflow_event, workflow_event.c.patient_id == str(pid), workflow_event.c.id == str(event_id))
        if not event or not event.detail.get('content'):
            fail(404, 'NOT_FOUND', 'Attachment not accessible')
        await record(conn, actor, "attachment_download", "patient", str(pid), event_id=str(event_id))
        return Response(base64.b64decode(event.detail['content']), media_type=event.detail['mime'],
            headers={'Content-Disposition': 'attachment', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
