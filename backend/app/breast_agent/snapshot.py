import hashlib
import json
from datetime import datetime

from sqlalchemy import JSON, String, literal, func, select, type_coerce

from ..domain import fail, owned_patient
from ..schema_v1 import patient, encounter, image, ai_task, triage_assessment
from ..schema_v2 import triage_override
from ..schema_v8 import breast_clinical_profile
from ..schema_v9 import workflow_event
from ..schema_v10 import followup_plan


async def resolve(conn, actor, patient_id):
    pid = patient_id or actor.patient_id
    if not pid:
        fail(422, "AGENT_PATIENT_REQUIRED", "请选择患者")
    person = await owned_patient(conn, actor, str(pid))
    if not person.is_simulated:
        fail(403, "AGENT_SIMULATED_ONLY", "仅用于模拟患者")
    return person


def event_query(conn):
    c = workflow_event.c
    if conn.dialect.name == "sqlite":
        detail = type_coerce(func.json_remove(c.detail, "$.content"), JSON)
    else:
        detail = c.detail.op("-")(literal("content", String))
    return select(c.id, c.kind, c.title, c.created_at, detail.label("detail"))


def canonical_value(value):
    return value.isoformat() if isinstance(value, datetime) else str(value)


async def compute_snapshot(conn, pid):
    visits = select(encounter.c.id).where(encounter.c.patient_id == pid)
    assessments = select(triage_assessment.c.id).where(triage_assessment.c.encounter_id.in_(visits))
    t, i = ai_task.c, image.c
    queries = {
        patient: select(patient).where(patient.c.id == pid),
        breast_clinical_profile: select(breast_clinical_profile).where(breast_clinical_profile.c.patient_id == pid),
        workflow_event: event_query(conn).where(workflow_event.c.patient_id == pid),
        followup_plan: select(followup_plan).where(followup_plan.c.patient_id == pid),
        encounter: select(encounter).where(encounter.c.patient_id == pid),
        triage_assessment: select(triage_assessment).where(triage_assessment.c.id.in_(assessments)),
        triage_override: select(triage_override).where(triage_override.c.assessment_id.in_(assessments)),
        ai_task: select(t.id, t.status, t.error_code, t.finished_at).where(
            t.encounter_id.in_(visits), t.task_type == "triage_support"),
        image: select(i.id, i.encounter_id, i.quality_status, i.capture_time, i.source, i.anatomical_site)
            .where(i.encounter_id.in_(visits)),
    }
    state = {}
    for table, query in queries.items():
        rows = await conn.execute(query.order_by(*table.primary_key.columns))
        state[table.name] = [dict(row) for row in rows.mappings()]
    payload = json.dumps(state, sort_keys=True, separators=(",", ":"), default=canonical_value)
    return hashlib.sha256(payload.encode()).hexdigest()
