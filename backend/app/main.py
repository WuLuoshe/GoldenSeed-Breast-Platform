import asyncio
import hashlib
import logging
import math
from collections import defaultdict
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import delete, insert, select, text, update

from . import contracts as C, settings as cfg
from .auth import Actor, login, rate_limit, rate_limit_login, roles
from .db import engine, now, one, reserve_sqlite_write, uid
from .domain import fail, owned_encounter, owned_image, owned_patient, record, require_image_consent, upsert
from .fixtures import SYNTHETIC
from .http_errors import PrivateHTTPErrors
from .http_guard import HTTPGuard, JSONInputRoute
from .rules import validate_rules
from .schema_v1 import (
    ai_task as T, consent, encounter, followup_plan, image, lesion_annotation,
    patient, questionnaire_response, questionnaire_template, triage_assessment, triage_ruleset,
)
from .schema_v2 import triage_override
from .schema_v3 import audit_log
from .storage import seal, storage, unseal
from .tasks import comparable, enqueue, image_allowed, passed, task_output, triage_inputs
from .wsi_routes import router as wsi_router
from .breast_triage.routes import router as triage_router
from .breast_routes import router as breast_router
from .breast_pcr_routes import router as pcr_router
from .breast_workflow import router as breast_workflow_router
from .breast_kb.routes import router as breast_kb_router
from .breast_agent.routes import router as breast_agent_router
from .breast_agent.session_routes import router as breast_agent_sessions_router
from .breast_memory.routes import router as breast_memory_router
from .ct_routes import router as ct_router
from .v1_routes import router as v1_router
from .workspace_routes import router as workspace_router

log = logging.getLogger(__name__)
EXPECTED_ALEMBIC_REVISION = "0011"
ERRORS = {401:"Authentication required",403:"Role denied",404:"Object not accessible",
    408:"Request body timeout",409:"Business precondition or version conflict",413:"Request body too large",
    415:"Unsupported image type",422:"Invalid request",429:"Rate limit exceeded",
    500:"Internal error",503:"Service unavailable"}
app = FastAPI(title="乳腺智护 · Local demo", version="0.1.0",
    description="Local-only nonclinical prototype. Bearer JWT. Use Idempotency-Key on image and task submissions.",
    responses={code:{"model":C.Error,"description":desc} for code,desc in ERRORS.items()},
    openapi_url=None, redoc_url=None, docs_url=None)
app.add_middleware(PrivateHTTPErrors)
app.add_middleware(HTTPGuard)
app.router.route_class = JSONInputRoute
app.include_router(v1_router)
app.include_router(ct_router)
app.include_router(workspace_router)
app.include_router(breast_router)
app.include_router(wsi_router)
app.include_router(triage_router)
app.include_router(breast_workflow_router)
app.include_router(pcr_router)
app.include_router(breast_agent_router)
app.include_router(breast_agent_sessions_router)
app.include_router(breast_memory_router)
app.include_router(breast_kb_router)
All = Annotated[Actor, Depends(roles("screener","clinician","admin"))]
ImageReaders = Annotated[Actor, Depends(roles("screener","clinician","admin","patient"))]
Capture = Annotated[Actor, Depends(roles("screener","admin"))]
Review = Annotated[Actor, Depends(roles("clinician","admin"))]
Admin = Annotated[Actor, Depends(roles("admin"))]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1,max_length=100,pattern=r"^[A-Za-z0-9_.:-]+$")]
API = "/v1"

@app.exception_handler(RequestValidationError)
async def bad_request(request, exc):
    return JSONResponse(status_code=422, content={"detail":{"code":"VALIDATION_ERROR",
        "message":"Request does not match the documented schema"}})

@app.get("/health", tags=["operations"])
async def health() -> dict[str,str]:
    try:
        async with asyncio.timeout(2), engine.connect() as conn:
            revision = await conn.scalar(text("SELECT version_num FROM alembic_version"))
        if revision != EXPECTED_ALEMBIC_REVISION:
            raise RuntimeError("Wrong schema revision")
    except Exception:
        fail(503,"NOT_READY","Database or migration not ready")
    return {"status":"ok"}

@app.get("/openapi.json", include_in_schema=False)
async def openapi_document(actor: Admin):
    return JSONResponse(app.openapi())

@app.post(API+"/auth/token", tags=["auth"])
async def token(data: C.Login, request: Request) -> C.Token:
    await rate_limit_login(request.client.host if request.client else "unknown")
    return C.Token(access_token=await login(data.username, data.password.get_secret_value()))

@app.post(API+"/patients", status_code=201, tags=["timeline"], response_model=C.PatientOut)
async def patient_create(data: C.PatientIn, actor: Capture):
    row = data.model_dump() | {"id":uid(),"owner_id":actor.id,"created_at":now()}
    async with engine.begin() as conn:
        await conn.execute(insert(patient).values(**row))
        await record(conn,actor,"patient_created","patient",row["id"])
    return {k:v for k,v in row.items() if k != "owner_id"}

@app.post(API+"/patients/{pid}/image-consents", status_code=201, tags=["consent"], response_model=C.ConsentOut)
async def consent_create(pid: UUID,data: C.ConsentIn,actor: Capture):
    async with engine.begin() as conn:
        await owned_patient(conn,actor,str(pid))
        row = {"id":uid(),"patient_id":str(pid),"recorded_by":actor.id,
               "granted_at":now(),"revoked_at":None,"evidence_ref":str(data.evidence_ref)}
        await conn.execute(insert(consent).values(**row))
        await record(conn,actor,"consent_recorded","image_ai_consent",row["id"])
    return {k:v for k,v in row.items() if k != "recorded_by"}

@app.post(API+"/patients/{pid}/image-consents/{cid}/revoke", tags=["consent"], response_model=C.ConsentOut)
async def consent_revoke(pid:UUID,cid:UUID,actor:Capture):
    async with engine.begin() as conn:
        await owned_patient(conn,actor,str(pid))
        row = await one(conn,consent,consent.c.patient_id==str(pid),consent.c.id==str(cid))
        if not row:
            fail(404,"NOT_FOUND","Consent not found")
        changed = (await conn.execute(update(consent).where(consent.c.id==str(cid),consent.c.revoked_at.is_(None))
                    .values(revoked_at=now()).returning(consent))).mappings().first()
        if changed:
            await record(conn,actor,"consent_revoked","image_ai_consent",str(cid))
        row = changed or await one(conn,consent,consent.c.id==str(cid))
    return {k:v for k,v in row.items() if k != "recorded_by"}

@app.post(API+"/encounters", status_code=201, tags=["timeline"], response_model=C.VisitOut)
async def visit_create(data:C.VisitIn,actor:Capture):
    row = data.model_dump(mode="json") | {"id":uid(),"screener_id":actor.id,
                                          "captured_at":now(),"status":"registered"}
    async with engine.begin() as conn:
        await owned_patient(conn,actor,row["patient_id"])
        await conn.execute(insert(encounter).values(**row))
        await record(conn,actor,"encounter_registered","encounter",row["id"])
    return row

async def insert_version(conn, table, row, actor, action):
    query = upsert(conn,table).values(**row).on_conflict_do_nothing(index_elements=["version"])
    if not (await conn.execute(query)).rowcount:
        fail(409,"VERSION_EXISTS","Create a new version; existing versions are immutable through the API")
    # Version strings are in detail; target_id remains uniformly a UUID.
    await record(conn,actor,action,table.name,uid(),version=row["version"])
    return row

@app.post(API+"/questionnaire-templates", status_code=201, tags=["questionnaires"], response_model=C.TemplateOut)
async def template_create(data:C.TemplateIn,actor:Admin):
    if len({x.linkId for x in data.items}) != len(data.items):
        fail(422,"DUPLICATE_LINK_ID","Question linkId must be unique")
    async with engine.begin() as conn:
        return await insert_version(conn,questionnaire_template,
            data.model_dump(mode="json") | {"created_at":now()},actor,"template_created")

@app.get(API+"/questionnaire-templates/{version}", tags=["questionnaires"], response_model=C.TemplateOut)
async def template_get(version:C.Version,actor:All):
    async with engine.connect() as conn:
        row = await one(conn,questionnaire_template,questionnaire_template.c.version==version)
    if not row:
        fail(404,"NOT_FOUND","Template not found")
    return dict(row)

def validate_answers(items, answers):
    item_map = {item["linkId"]:item for item in items}
    if set(answers) - item_map.keys():
        fail(422,"INVALID_ANSWERS","Unknown question linkId")
    for name,item in item_map.items():
        if name not in answers:
            if item["required"]:
                fail(422,"INVALID_ANSWERS","Required answer missing")
            continue
        value,opts = answers[name],item["options"]
        kind = item["type"]
        valid = ((kind == "boolean" and type(value) is bool)
            or (kind == "number" and (type(value) is int and abs(value) <= 10**100
                                      or type(value) is float and math.isfinite(value)))
            or (kind == "single" and isinstance(value,str) and value in opts)
            or (kind == "multiple" and isinstance(value,list) and len(value)==len(set(value)) and set(value)<=set(opts))
            or (kind == "text" and isinstance(value,str) and len(value)<=500))
        if not valid:
            fail(422,"INVALID_ANSWERS","Answer does not match its question type or options")

@app.post(API+"/encounters/{eid}/questionnaire-responses", status_code=201, tags=["questionnaires"], response_model=C.ResponseOut)
async def response_create(eid:UUID,data:C.ResponseIn,actor:Capture):
    row = data.model_dump(mode="json") | {"id":uid(),"encounter_id":str(eid),
                                           "author_id":actor.id,"created_at":now()}
    async with engine.begin() as conn:
        await owned_encounter(conn,actor,str(eid))
        template = await one(conn,questionnaire_template,questionnaire_template.c.version==data.template_version)
        if not template:
            fail(404,"NOT_FOUND","Template not found")
        validate_answers(template["items"],row["answers"])
        if not (await conn.execute(upsert(conn,questionnaire_response).values(**row)
            .on_conflict_do_nothing(index_elements=["encounter_id","template_version"]))).rowcount:
            fail(409,"RESPONSE_EXISTS","Encounter already has a response for this version")
        await record(conn,actor,"questionnaire_recorded","questionnaire_response",row["id"])
    return row

@app.post(API+"/rulesets", status_code=201, tags=["triage"], response_model=C.RulesetOut)
async def rules_create(data:C.RulesetIn,actor:Admin):
    validate_rules(data.rules)
    async with engine.begin() as conn:
        return await insert_version(conn,triage_ruleset,data.model_dump(mode="json") | {"created_at":now()},
                                    actor,"ruleset_created")

@app.get(API+"/rulesets/{version}", tags=["triage"], response_model=C.RulesetOut)
async def rules_get(version:C.Version,actor:Review):
    async with engine.connect() as conn:
        row = await one(conn,triage_ruleset,triage_ruleset.c.version==version)
    if not row:
        fail(404,"NOT_FOUND","Rule version not found")
    return dict(row)

IMAGE_REQUEST = {"requestBody":{"required":True,"content":{
    "image/png":{"schema":{"type":"string","format":"binary"}},
    "image/jpeg":{"schema":{"type":"string","format":"binary"}}}}}

@app.post(API+"/encounters/{eid}/images", status_code=202, tags=["images"], response_model=C.UploadOut,
          description="Upload an exact approved fixture. Public images require a valid consent_id "
                      "for the same patient, even when their digest is approved.",
          openapi_extra=IMAGE_REQUEST)
async def image_upload(eid:UUID,request:Request,actor:Capture,key:Key,
        source:Literal["synthetic","public"]="synthetic", anatomical_site:C.Code|None=None,
        consent_id:UUID|None=None):
    await rate_limit(actor.id,cfg.UPLOADS_PER_MIN)
    media = request.headers.get("content-type","").split(";")[0].strip().lower()
    if media not in {"image/png","image/jpeg"} or request.headers.get("content-encoding","identity") != "identity":
        fail(415,"INVALID_MEDIA_TYPE","Use raw PNG or JPEG bytes without content encoding")
    length = request.headers.get("content-length")
    if length and (not length.isdecimal() or len(length) > 12 or int(length) > cfg.MAX_BYTES):
        fail(413,"IMAGE_TOO_LARGE","Image exceeds the configured byte limit")
    async with engine.connect() as conn:
        _,person = await owned_encounter(conn,actor,str(eid))
        if not person.is_simulated:
            fail(403,"REAL_IMAGE_DISABLED","Real patient intake is disabled")
    body = bytearray()
    async for chunk in request.stream():
        if len(body)+len(chunk)>cfg.MAX_BYTES:
            fail(413,"IMAGE_TOO_LARGE","Image exceeds the configured byte limit")
        body.extend(chunk)
    if not body.startswith(b"\x89PNG\r\n\x1a\n" if media=="image/png" else b"\xff\xd8\xff"):
        fail(415,"INVALID_IMAGE","Image signature does not match content type")
    digest = hashlib.sha256(body).hexdigest()
    if digest not in (SYNTHETIC if source=="synthetic" else cfg.PUBLIC_DIGESTS):
        fail(403,"IMAGE_NOT_APPROVED","Only approved demo fixtures are permitted")
    image_id, object_id, lane = uid(),uid(),"deidentified"
    reference = str(consent_id) if consent_id else None
    if source == "public" and reference is None:
        fail(409, "CONSENT_REQUIRED", "Approved public images require an image AI evidence reference")
    identity = {"encounter_id":str(eid),"digest":digest,"media_type":media,
                "source":source,"site":anatomical_site,"consent_id":reference}
    store = storage()
    stored = False
    try:
        async with engine.begin() as conn:
            if reference:
                await reserve_sqlite_write(conn)
            _,person = await owned_encounter(conn,actor,str(eid))
            if reference:
                await require_image_consent(conn, reference, person.id, lock=True)
            await conn.execute(insert(image).values(id=image_id,encounter_id=str(eid),source=source,
                storage_key=seal(image_id,object_id,lane),media_type=media,consent_id=reference,
                capture_time=now(),anatomical_site=anatomical_site,quality_status="pending"))
            row, created = await enqueue(conn,actor,"quality_check",str(eid),image_id,{"image_id":image_id},
                                         key,request_identity=identity)
            if created:
                await store.put(lane,object_id,bytes(body))
                stored = True
                await record(conn,actor,"image_uploaded","image",image_id,source=source,consent_id=reference)
            else:
                await conn.execute(delete(image).where(image.c.id==image_id))
    except Exception:
        # Leave a potentially committed object intact if commit acknowledgement was lost.
        # Reconcile unreferenced objects offline; never remove an object with an uncertain DB outcome.
        if stored:
            log.warning("Upload transaction outcome uncertain; reconcile unreferenced objects offline")
        raise
    return {"image_id":row.image_id,"task_id":row.id,"status":"pending"}

@app.get(API+"/images/{iid}", tags=["images"], response_model=C.ImageOut)
async def image_info(iid:UUID,actor:ImageReaders):
    async with engine.begin() as conn:
        row,_,person = await owned_image(conn,actor,str(iid))
        if actor.role == "patient":
            await image_allowed(conn,row,person)
        await record(conn,actor,"view_record","image",str(iid))
    return dict(row)

@app.get(API+"/images/{iid}/content", tags=["images"], response_class=Response,
         responses={200:{"content":{"image/png":{},"image/jpeg":{}}}})
async def image_content(iid:UUID,actor:ImageReaders):
    async with engine.begin() as conn:
        if actor.role == "patient":
            await reserve_sqlite_write(conn)
        row,_,person = await owned_image(conn,actor,str(iid))
        if actor.role == "patient":
            await image_allowed(conn,row,person,lock=True)
        lane,key = unseal(row.id,row.storage_key)
        data = await storage().get(lane,key)
        await record(conn,actor,"view_image","image",str(iid))
    return Response(data,media_type=row.media_type,headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

@app.post(API+"/images/{iid}/annotations", status_code=201,tags=["images"],response_model=C.AnnotationOut)
async def annotation_create(iid:UUID,data:C.AnnotationIn,actor:Review):
    row = data.model_dump(mode="json") | {"id":uid(),"image_id":str(iid),"annotator_id":actor.id,"created_at":now()}
    async with engine.begin() as conn:
        await owned_image(conn,actor,str(iid))
        await conn.execute(insert(lesion_annotation).values(**row))
        await record(conn,actor,"annotation_created","lesion_annotation",row["id"],image_id=str(iid))
    return row

@app.get(API+"/images/{iid}/annotations",tags=["images"],response_model=list[C.AnnotationOut])
async def annotation_list(iid:UUID,actor:All):
    async with engine.begin() as conn:
        await owned_image(conn,actor,str(iid))
        rows = await listed(conn,lesion_annotation,lesion_annotation.c.image_id==str(iid),order=lesion_annotation.c.created_at)
        await record(conn,actor,"view_record","image",str(iid),section="annotations")
    return rows

@app.post(API+"/tasks/lesion-detection",status_code=202,tags=["tasks"],response_model=C.TaskOut)
async def task_detect(data:C.DetectIn,key:Key,actor:All):
    async with engine.begin() as conn:
        row,visit,person = await owned_image(conn,actor,str(data.image_id))
        await image_allowed(conn,row,person)
        passed(row)
        job,_ = await enqueue(conn,actor,"lesion_detection",visit.id,row.id,data.model_dump(mode="json"),key)
    return task_output(job)

@app.post(API+"/tasks/longitudinal-compare",status_code=202,tags=["tasks"],response_model=C.TaskOut)
async def task_compare(data:C.CompareIn,key:Key,actor:Review):
    payload = data.model_dump(mode="json", exclude_none=True)
    async with engine.begin() as conn:
        await owned_image(conn,actor,str(data.baseline_image_id))
        _,visit,_ = await owned_image(conn,actor,str(data.followup_image_id))
        await comparable(conn,str(data.baseline_image_id),str(data.followup_image_id),
                         lesion_id=payload.get("lesion_id"))
        job,_ = await enqueue(conn,actor,"longitudinal_compare",visit.id,str(data.followup_image_id),
                              payload,key)
    return task_output(job)

@app.post(API+"/tasks/triage",status_code=202,tags=["triage"],response_model=C.TaskOut)
async def task_triage(data:C.TriageIn,key:Key,actor:Review):
    payload = data.model_dump(mode="json")
    async with engine.begin() as conn:
        await owned_encounter(conn,actor,str(data.encounter_id))
        await triage_inputs(conn,str(data.encounter_id),payload)
        job,_ = await enqueue(conn,actor,"triage_support",str(data.encounter_id),None,payload,key)
    return task_output(job)

@app.post(API+"/triage-assessments/{aid}/override",status_code=201,tags=["triage"],
          response_model=C.TriageOverrideOut)
async def override_triage(aid: UUID, data: C.TriageOverrideIn, actor: Review):
    async with engine.begin() as conn:
        assessment = await one(conn, triage_assessment, triage_assessment.c.id == str(aid))
        if not assessment:
            fail(404, "NOT_FOUND", "Assessment not found")
        await owned_encounter(conn, actor, assessment.encounter_id)
        values = data.model_dump() | {"id": uid(), "assessment_id": str(aid), "reviewer_id": actor.id,
                                     "reviewed_at": now()}
        stmt = upsert(conn, triage_override).values(**values).on_conflict_do_nothing(
            index_elements=["assessment_id"]).returning(triage_override)
        created = (await conn.execute(stmt)).mappings().first()
        if created:
            await record(conn, actor, "triage_override", "triage_assessment", str(aid),
                         override_id=created.id, previous_level=assessment.level, level=data.level,
                         rule_version=assessment.rule_version, reason_code=data.reason_code)
            return dict(created)
        saved = await one(conn, triage_override, triage_override.c.assessment_id == str(aid))
        if (saved.reviewer_id, saved.level, saved.reason_code) == (actor.id, data.level, data.reason_code):
            return dict(saved)
        fail(409, "TRIAGE_OVERRIDE_EXISTS", "Assessment already has a recorded specialist decision")

async def owned_task(conn,actor,tid):
    row = await one(conn,T,T.c.id==tid)
    if not row:
        fail(404,"NOT_FOUND","Task not found")
    await owned_encounter(conn,actor,row.encounter_id)
    return row

@app.get(API+"/tasks/{tid}",tags=["tasks"],response_model=C.TaskOut)
async def task_get(tid:UUID,actor:All):
    async with engine.begin() as conn:
        row = await owned_task(conn,actor,str(tid))
        await record(conn,actor,"view_record","ai_task",row.id)
    return task_output(row)

@app.post(API+"/tasks/{tid}/cancel",tags=["tasks"],response_model=C.TaskOut)
async def task_cancel(tid:UUID,actor:All):
    async with engine.begin() as conn:
        row = await owned_task(conn,actor,str(tid))
        if row.requested_by != actor.id and actor.role != "admin":
            fail(403,"FORBIDDEN","Only requester or admin may cancel")
        changed = (await conn.execute(update(T).where(T.c.id==str(tid),T.c.status.in_(["pending","running"]))
            .values(status="cancelled",finished_at=now(),lease_until=None,lease_token=None,
                    error_code=None,error_message=None).returning(T))).mappings().first()
        if changed:
            await record(conn,actor,"task_cancelled","ai_task",str(tid),status="cancelled")
        else:
            changed = await one(conn,T,T.c.id==str(tid))
            if changed.status != "cancelled":
                fail(409,"TASK_TERMINAL","Finished tasks cannot be cancelled")
    return task_output(changed)

async def listed(conn,table,*conditions,order,limit=None):
    stmt = select(table).where(*conditions).order_by(order)
    if limit is not None:
        stmt = stmt.limit(limit)
    return [dict(x) for x in (await conn.execute(stmt)).mappings()]

async def read_timeline(conn, patient_row):
    person = dict(patient_row)
    person.pop("owner_id")
    pid = patient_row.id
    visits = await listed(conn,encounter,encounter.c.patient_id==pid,order=encounter.c.captured_at)
    events = {}
    for name, table, timestamp in (
        ("images", image, image.c.capture_time),
        ("responses", questionnaire_response, questionnaire_response.c.created_at),
        ("assessments", triage_assessment, triage_assessment.c.assessed_at),
    ):
        query = select(table).join(encounter, table.c.encounter_id == encounter.c.id).where(
            encounter.c.patient_id == pid).order_by(table.c.encounter_id, timestamp, table.c.id)
        by_encounter = defaultdict(list)
        for row in (await conn.execute(query)).mappings():
            by_encounter[row.encounter_id].append(dict(row))
        events[name] = by_encounter

    query = (
        select(triage_override)
        .join(triage_assessment, triage_override.c.assessment_id == triage_assessment.c.id)
        .join(encounter, triage_assessment.c.encounter_id == encounter.c.id)
        .where(encounter.c.patient_id == pid)
    )
    overrides = {row.assessment_id: dict(row) for row in (await conn.execute(query)).mappings()}
    for visit in visits:
        for name, by_encounter in events.items():
            visit[name] = by_encounter.get(visit["id"], [])
        for assessment in visit["assessments"]:
            decision = overrides.get(assessment["id"])
            assessment["override"] = decision
            assessment["effective_level"] = decision["level"] if decision else assessment["level"]
    plans = await listed(conn,followup_plan,followup_plan.c.patient_id==pid,order=followup_plan.c.scheduled_at)
    return C.Timeline.model_validate({"patient":person,"encounters":visits,"followups":plans})

@app.get(API+"/patients/{pid}/timeline",tags=["timeline"],response_model=C.Timeline)
async def timeline(pid:UUID,actor:All):
    async with engine.begin() as conn:
        timeline = await read_timeline(conn, await owned_patient(conn, actor, str(pid)))
        await record(conn,actor,"view_record","patient",str(pid))
    return timeline

@app.get(API+"/patients/{pid}/export",tags=["timeline"],response_model=C.Timeline)
async def export_patient(pid: UUID, actor: Admin, response: Response):
    async with engine.begin() as conn:
        person = await owned_patient(conn, actor, str(pid))
        if not person.is_simulated:
            fail(403, "FORBIDDEN", "Only simulated patient records can be exported")
        timeline = await read_timeline(conn, person)
        await record(conn, actor, "export", "patient", str(pid), format="timeline_json",
                     encounter_count=len(timeline.encounters))
    response.headers["Content-Disposition"] = 'attachment; filename="breastcare-timeline.json"'
    response.headers["Cache-Control"] = "no-store"
    return timeline

@app.post(API+"/followups/{fid}/complete",tags=["followups"],response_model=C.FollowupOut)
async def followup_complete(fid:UUID,actor:Review):
    from .breast_workflow import INTERVALS
    from .schema_v8 import breast_clinical_profile as profile
    from .schema_v9 import workflow_event
    from .schema_v10 import followup_plan as breast_plan

    async with engine.begin() as conn:
        row = await one(conn, breast_plan, breast_plan.c.id == str(fid))
        if not row:
            fail(404,"NOT_FOUND","Follow-up plan not found")
        await owned_patient(conn, actor, row.patient_id)
        event = (await conn.execute(select(
            workflow_event.c.detail["frequency"].as_string().label("frequency"),
            profile.c.lesion_nature.label("current_nature"),
        ).outerjoin(profile, profile.c.patient_id == workflow_event.c.patient_id).where(
            workflow_event.c.id == str(fid), workflow_event.c.patient_id == row.patient_id,
            workflow_event.c.kind == "followup_plan",
        ))).mappings().first()
        if event and row.status == "planned":
            if event.current_nature != row.lesion_nature:
                fail(409, "NOT_READY", "Follow-up plan no longer matches the clinical profile")
            if INTERVALS.get(event.frequency) is not None:
                fail(409, "NOT_READY", "Submit workflow feedback and review it to complete recurring plans")
        changed = (await conn.execute(update(followup_plan).where(followup_plan.c.id==str(fid),followup_plan.c.status=="planned")
            .values(status="completed",completed_at=now()).returning(followup_plan))).mappings().first()
        if changed:
            await record(conn,actor,"followup_completed","followup_plan",str(fid))
        row = changed or await one(conn,followup_plan,followup_plan.c.id==str(fid))
        if row is None:
            fail(409, "NOT_READY", "Follow-up plan is no longer active")
    return dict(row)

@app.get(API+"/audit",tags=["operations"],response_model=list[C.AuditOut])
async def audit_list(actor:Admin,target_id:UUID|None=None,limit:Annotated[int,Query(ge=1,le=500)]=100):
    conditions = [] if target_id is None else [audit_log.c.target_id==str(target_id)]
    async with engine.begin() as conn:
        rows = await listed(conn,audit_log,*conditions,order=audit_log.c.timestamp.desc(),limit=limit)
        await record(conn,actor,"view_audit","audit_log",str(target_id) if target_id else uid(),limit=limit)
    return rows
