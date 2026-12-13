import asyncio
import hashlib
import json
import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, func, insert, or_, select, update

from . import settings as cfg
from .contracts import Comparison, LesionResult, Quality
from .db import audit, aware, engine, expire_quotas, now, one, reserve_sqlite_write, uid
from .domain import Problem, fail, record, require_image_consent, upsert
from .idempotency import fingerprint
from .providers import provider
from .rules import evaluate
from .schema_v1 import (encounter, followup_plan, image, lesion_annotation,
                       patient, questionnaire_response, triage_assessment, triage_ruleset)
from .schema_v4 import lesion_observation
from .schema_v5 import task as T

log = logging.getLogger(__name__)
DELIVERY_WINDOW_SECONDS = 30
last_quota_cleanup_minute = None

def task_output(row):
    return dict(row) | {"task_id": row.id}

async def enqueue(conn, actor, kind, encounter_id, image_id, payload, key, *, request_identity=None):
    key = fingerprint(actor.id, key)
    digest = hashlib.sha256(json.dumps([kind, request_identity or payload], sort_keys=True).encode()).hexdigest()
    if conn.dialect.name == "postgresql":
        # SQLite already serializes writes. Use a per-actor lock for the PostgreSQL count.
        lock_id = int.from_bytes(UUID(actor.id).bytes[:8], signed=True)
        await conn.execute(select(func.pg_advisory_xact_lock(lock_id)))
    t = now()
    query = upsert(conn, T).values(id=uid(), task_type=kind, encounter_id=encounter_id,
        image_id=image_id, input_ref=payload, requested_by=actor.id, idempotency_key=key,
        request_hash=digest, status="pending", retry_count=0, attempt=0, available_at=t, created_at=t)
    row = (await conn.execute(query.on_conflict_do_nothing(
        index_elements=["requested_by","idempotency_key"]).returning(T))).mappings().first()
    if row:
        pending = await conn.scalar(select(func.count()).select_from(T).where(
            T.c.requested_by == actor.id, T.c.status.in_(("pending", "running"))))
        if pending > cfg.TASKS_PER_ACCOUNT:
            fail(429, "TASK_QUEUE_FULL", "Wait for an existing task to finish before submitting another")
        await record(conn, actor, "task_enqueued", "ai_task", row.id, task_type=kind, status="pending")
        return row, True
    row = await one(conn, T, T.c.requested_by == actor.id, T.c.idempotency_key == key)
    if not row or row.request_hash != digest:
        fail(409,"IDEMPOTENCY_CONFLICT","Idempotency key used for a different request")
    return row, False

async def image_allowed(conn, row, person, *, lock=False):
    if row.consent_id:
        await require_image_consent(conn, row.consent_id, person.id, lock=lock)
    elif not (person.is_simulated and row.source == "synthetic"):
        fail(409, "CONSENT_REQUIRED", "Separate image AI consent is required")

def passed(row):
    if row.quality_status != "passed":
        fail(409,"QUALITY_NOT_PASSED","Image quality has not passed")

async def image_for(conn, image_id, *, lock=False):
    row = await one(conn, image, image.c.id == image_id)
    if not row:
        fail(404,"NOT_FOUND","Image not found")
    visit = await one(conn, encounter, encounter.c.id == row.encounter_id)
    person = await one(conn, patient, patient.c.id == visit.patient_id)
    await image_allowed(conn, row, person, lock=lock)
    return row, visit, person

def comparison_annotations(image_ids, lesion_id):
    query = select(lesion_annotation).where(lesion_annotation.c.image_id.in_(image_ids))
    if lesion_id:
        query = query.join(lesion_observation, lesion_observation.c.annotation_id == lesion_annotation.c.id)
        query = query.where(lesion_observation.c.lesion_id == lesion_id)
    return query

async def comparable(conn, baseline_id, followup_id, *, lock=False, lesion_id=None):
    baseline, a, p = await image_for(conn, baseline_id, lock=lock)
    followup, b, q = await image_for(conn, followup_id, lock=lock)
    if not baseline.anatomical_site or not followup.anatomical_site:
        fail(409,"ANATOMICAL_SITE_REQUIRED","Images are not comparable: anatomical site is missing")
    if p.id != q.id or a.id == b.id or aware(b.captured_at) <= aware(a.captured_at) or baseline.anatomical_site != followup.anatomical_site:
        fail(409,"IMAGES_NOT_COMPARABLE","Use the same patient and site across two chronological encounters")
    passed(baseline)
    passed(followup)
    if lesion_id:
        query = comparison_annotations([baseline.id, followup.id], lesion_id)
        observed = set(await conn.scalars(query.with_only_columns(lesion_annotation.c.image_id)))
        if observed != {baseline.id, followup.id}:
            fail(409, "LESION_MISMATCH", "Both images must have observations of the selected lesion")
    return baseline, followup

async def triage_inputs(conn, encounter_id, payload, *, lock=False):
    detection = await one(conn, T, T.c.id == payload["detection_task_id"], T.c.encounter_id == encounter_id,
                          T.c.task_type == "lesion_detection", T.c.status == "succeeded")
    if not detection:
        fail(409,"DETECTION_REQUIRED","A successful detection for this encounter is required")
    source, _, person = await image_for(conn, detection.image_id, lock=lock)
    passed(source)
    response = await one(conn, questionnaire_response, questionnaire_response.c.id == payload["response_id"],
                         questionnaire_response.c.encounter_id == encounter_id)
    rules = await one(conn, triage_ruleset, triage_ruleset.c.version == payload["rule_version"])
    if not response or not rules:
        fail(409,"TRIAGE_INPUT_REQUIRED","Questionnaire response and rule version are required")
    facts = {"image_risk": [detection.result["risk"]], "symptom": payload["symptoms"],
             "history": sorted(k for k,v in (person.risk_factors | response.answers).items() if v is True)}
    snapshot = {"facts": facts, "image_ai": detection.result, "image_id": source.id,
                "detection_task_id": detection.id, "response_id": response.id,
                "template_version": response.template_version, "consent_id": source.consent_id}
    return rules, person, snapshot

def asset(row):
    return {"image_id":row.id,"sealed_ref":row.storage_key}

async def calculate(job):
    kind = job.task_type
    payload = job.input_ref
    provider_instance = None if kind == "triage_support" else provider()
    # Read inputs after claiming. Release the connection before any provider I/O.
    async with engine.connect() as conn:
        if kind == "triage_support":
            rules, person, snapshot = await triage_inputs(conn, job.encounter_id, payload)
            level, match = evaluate(rules.rules, snapshot["facts"])
            return {"level": level, "rule_version": rules.version, "matched_rule": match, "simulated": True}, snapshot, person.id, "rules"
        if kind == "longitudinal_compare":
            lesion_id = payload.get("lesion_id")
            a,b = await comparable(conn,payload["baseline_image_id"],payload["followup_image_id"],
                                   lesion_id=lesion_id)
            annotations = (await conn.execute(comparison_annotations([a.id,b.id], lesion_id))).mappings().all()
            params = {"baseline":asset(a),"followup":asset(b),
                      "annotations":[{"image_id": x.image_id, "coordinates":x.coordinates, "kind":x.kind} for x in annotations]}
        else:
            row,_,_ = await image_for(conn, job.image_id)
            if kind == "lesion_detection":
                passed(row)
            params = {"image":asset(row)}
    handle = await provider_instance.submit({"kind":kind, "task_id":job.id, **params})
    raw = await provider_instance.get_result(handle)
    contract = {"quality_check":Quality,"lesion_detection":LesionResult,"longitudinal_compare":Comparison}[kind]
    result = contract.model_validate(raw).model_dump(mode="json")
    return result, None, None, provider_instance.name

def fence(job):
    return (T.c.id == job.id, T.c.status == "running",
            T.c.attempt == job.attempt, T.c.lease_token == job.lease_token)

async def claim(task_id):
    t = now()
    async with engine.begin() as conn:
        row = (await conn.execute(update(T).where(T.c.id == task_id,T.c.status == "pending",
            T.c.available_at <= t).values(status="running", attempt=T.c.attempt+1, started_at=t,
            lease_until=t+timedelta(seconds=cfg.TASK_TIMEOUT+5), lease_token=uid()).returning(T))).mappings().first()
        if row:
            await audit(conn,"worker","task_started","ai_task",row.id,status="running",attempt=row.attempt)
        return row

async def failure_callback(conn, job, code, message, retryable, *, expired=False):
    retry = retryable and job.retry_count < cfg.MAX_RETRIES
    t = now()
    where = [*fence(job), T.c.lease_until <= t if expired else T.c.lease_until > t]
    updated = await conn.execute(update(T).where(*where).values(
        status="pending" if retry else "failed", retry_count=job.retry_count + int(retry),
        available_at=t+timedelta(seconds=cfg.RETRY_DELAY), dispatch_after=None, lease_until=None, lease_token=None,
        finished_at=None if retry else t, error_code=code,error_message=message))
    if updated.rowcount:
        await audit(conn,"worker","task_retry" if retry else "task_failed","ai_task",job.id,
                    status="pending" if retry else "failed", error_code=code, attempt=job.attempt)

async def complete(job, result, snapshot, patient_id, source):
    async with engine.begin() as conn:
        t = now()
        # A fenced write obtains the row lock before any side effects; cancellation/recovery wins if already committed.
        guard = await conn.execute(update(T).where(*fence(job), T.c.lease_until > t).values(
            status="succeeded", finished_at=t, lease_token=None, lease_until=None,
            error_code=None,error_message=None))
        if not guard.rowcount:
            return
        if job.task_type == "triage_support":
            _,_,verified = await triage_inputs(conn,job.encounter_id,job.input_ref,lock=True)
            references = [{"image_id":verified["image_id"],"consent_id":verified["consent_id"]}]
            assessment_id, followup_id = uid(),uid()
            kind = job.input_ref.get("followup_type") or {
                "urgent":"recall","priority":"surveillance","routine":"recall"}[result["level"]]
            await conn.execute(insert(triage_assessment).values(id=assessment_id,encounter_id=job.encounter_id,
                task_id=job.id,input_summary=snapshot,level=result["level"],rule_version=result["rule_version"],
                matched_rule=result["matched_rule"],assessed_at=t))
            await conn.execute(insert(followup_plan).values(id=followup_id,patient_id=patient_id,
                source_encounter_id=job.encounter_id,assessment_id=assessment_id,followup_type=kind,
                scheduled_at=t+timedelta(days=cfg.FOLLOWUP_DAYS[kind]), status="planned",
                summary="模拟随访计划；须由临床人员核定。"))
            await conn.execute(update(encounter).where(encounter.c.id == job.encounter_id).values(status="assessed"))
            result |= {"assessment_id":assessment_id,"followup_id":followup_id}
            await audit(conn,job.requested_by,"triage_assessed","triage_assessment",assessment_id,
                        rule_version=result["rule_version"], level=result["level"])
            await audit(conn,job.requested_by,"followup_created","followup_plan",followup_id, followup_type=kind)
        elif job.task_type == "longitudinal_compare":
            images = await comparable(conn,job.input_ref["baseline_image_id"],
                                      job.input_ref["followup_image_id"],lock=True,
                                      lesion_id=job.input_ref.get("lesion_id"))
            references = [{"image_id":x.id,"consent_id":x.consent_id} for x in images]
        else:
            source_image,_,_ = await image_for(conn,job.image_id,lock=True)
            if job.task_type == "lesion_detection":
                passed(source_image)
            references = [{"image_id":source_image.id,"consent_id":source_image.consent_id}]
            if job.task_type == "quality_check":
                await conn.execute(update(image).where(image.c.id == job.image_id).values(
                    quality_status="passed" if result["passed"] else "rejected",quality_detail=result))
        await conn.execute(update(T).where(T.c.id == job.id).values(result=result))
        await audit(conn,job.requested_by,"ai_inference","ai_task",job.id,status="succeeded",
                    task_type=job.task_type, provider=source, attempt=job.attempt, image_inputs=references)

async def execute(task_id):
    job = await claim(task_id)
    if not job:
        return
    try:
        async with asyncio.timeout(cfg.TASK_TIMEOUT):
            calculated = await calculate(job)
            await complete(job,*calculated)
        return
    except Problem as exc:
        error = (exc.code,exc.message,False)
    except TimeoutError:
        error = ("TASK_TIMEOUT","Inference timed out",True)
    except Exception as exc:
        log.warning("Task %s failed with %s", job.id, type(exc).__name__)
        error = ("INFERENCE_FAILED","Inference provider or result processing failed",True)
    async with engine.begin() as conn:
        await failure_callback(conn,job,*error)

async def due(*, reserve_delivery=False):
    global last_quota_cleanup_minute
    t = now()
    minute = int(t.timestamp() // 60)
    if minute != last_quota_cleanup_minute:
        async with engine.begin() as conn:
            await expire_quotas(conn, minute)
        last_quota_cleanup_minute = minute
    async with engine.begin() as conn:
        if reserve_delivery:
            await reserve_sqlite_write(conn)
        expired = (await conn.execute(select(T).where(T.c.status=="running", T.c.lease_until<=t)
                   .order_by(T.c.lease_until).limit(100))).mappings().all()
        for row in expired:
            await failure_callback(conn,row,"LEASE_EXPIRED","Worker lease expired",True,expired=True)
        pending = select(T.c.id).where(T.c.status == "pending", T.c.available_at <= t).order_by(
            T.c.available_at, T.c.id).limit(100)
        if not reserve_delivery:
            return (await conn.scalars(pending)).all()

        pending = pending.where(or_(T.c.dispatch_after.is_(None), T.c.dispatch_after <= t))
        if conn.dialect.name == "postgresql":
            pending = pending.with_for_update(skip_locked=True)
        ids = (await conn.scalars(pending)).all()
        if ids:
            await conn.execute(update(T).where(T.c.id.in_(ids)).values(
                dispatch_after=t + timedelta(seconds=DELIVERY_WINDOW_SECONDS)))
        return ids
