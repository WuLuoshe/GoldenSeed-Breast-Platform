from dataclasses import dataclass, field
import hashlib
import re

from sqlalchemy import case, func, select

from ..breast_guard import build_patient_guidance, evaluate_clinical_conflicts
from ..db import now
from ..breast_routes import profile_with_birads
from ..schema_v1 import encounter, image, ai_task, triage_assessment
from ..schema_v2 import triage_override
from ..schema_v9 import workflow_event
from ..schema_v10 import followup_plan
from .contracts import AgentCitation
from .guardrails import CLINICAL, JARGON, compact, risk_text, unsafe_patient_kb
from .snapshot import event_query

OVERVIEW, PROFILE, PATHOLOGY, TRIAGE, FOLLOWUP, TIMELINE = (
    "get_patient_overview", "get_clinical_profile", "get_pathology_review",
    "get_triage_status", "get_followup_status", "get_care_timeline",
)
STAFF_ONLY = {PATHOLOGY, TRIAGE}
LABELS = dict(zip((OVERVIEW, PROFILE, PATHOLOGY, TRIAGE, FOLLOWUP, TIMELINE),
                  ("患者概况", "临床档案", "病理复核", "分诊状态", "随访安排", "就诊时间线")))
UPCOMING = re.compile("下次|下回|下一次|几号|哪天|何时|什么时候|啥时候|多久后")
FOLLOW_KINDS = {"followup_plan", "followup_cancelled", "feedback", "task_complete", "appointment", "appointment_cancel"}
VISIBLE = FOLLOW_KINDS | {"symptom", "document", "message", "wsi_mark"}
NATURE = dict(pending="待医生复核", benign="良性", malignant="恶性", excluded="已排除")
STAGE = dict(stage1_assessment="初步评估", stage2_benign="良性管理", stage2_malignant="恶性管理",
             stage3_followup="长期随访", closed="已结束")
MARKERS = "er_status er_percent pr_status pr_percent her2_status ki67_percent molecular_subtype pcr_response"
e = workflow_event.c
p = followup_plan.c


@dataclass
class Result:
    name: str
    tabs: list[str]
    lines: list = field(default_factory=list)
    citations: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def cite(self, source, sid, fields, label, at=None):
        if source == "patient_guidance":
            sid = hashlib.sha256(f"patient_guidance:{sid}".encode()).hexdigest()
        names = fields.split() if isinstance(fields, str) else fields
        for offset in range(0, len(names), 8):
            self.citations.append(AgentCitation(id="", tool=self.name, source_type=source, source_id=sid,
                fields=names[offset:offset+8], label=label, observed_at=at))

    def describe(self, row, fields, label):
        values = [f"{key}={str(row[key])[:200]}" for key in fields.split() if row.get(key) not in (None, "")]
        self.lines.append(label + "：" + ("，".join(values) or "暂无记录"))


async def rows(conn, query, timestamp, limit=20):
    return (await conn.execute(query.order_by(timestamp.desc(), timestamp.table.c.id.desc()).limit(limit))).mappings().all()


async def events(conn, pid, patient, kinds=None, limit=20):
    query = (select(e.id, e.kind, e.title, e.created_at) if patient else event_query(conn)).where(e.patient_id == pid)
    if patient:
        query = query.where(e.kind.in_(VISIBLE))
    if kinds:
        query = query.where(e.kind.in_(kinds))
    return await rows(conn, query, e.created_at, limit)


def event_detail(event):
    return event.detail if isinstance(event.detail, dict) else {}


def title(event, patient):
    if patient and re.search(JARGON + "|" + CLINICAL + "|确诊|_|分诊|复发风险|分型|免疫组化", compact(event.title), re.I):
        return "诊疗记录更新"
    return event.title


def follow_tab(actor):
    return "timeline" if actor.role == "screener" else "followup"


async def latest_assessment(conn, pid):
    a = triage_assessment.c
    visits = select(encounter.c.id).where(encounter.c.patient_id == pid)
    found = await rows(conn, select(triage_assessment).where(a.encounter_id.in_(visits)), a.assessed_at, 1)
    if not found:
        return None, None
    override = await conn.execute(select(triage_override).where(triage_override.c.assessment_id == found[0].id))
    return found[0], override.mappings().first()


def conflicts(result, pid, warnings):
    for warning in warnings:
        result.flags.append(warning.code)
        result.cite("derived_conflict", pid, warning.fields, warning.code)


async def get_patient_overview(conn, actor, person, question):
    pid, patient = person.id, actor.role == "patient"
    result = Result(OVERVIEW, ["profile", follow_tab(actor), "timeline"])
    profile = dict(await profile_with_birads(conn, pid) or {})
    warnings, manual = evaluate_clinical_conflicts(profile)
    result.meta.update(has_conflict=bool(warnings), birads_present=bool(profile.get("birads")),
                       birads_reviewed=bool(profile.get("birads")))
    guidance = build_patient_guidance(profile, is_initialized=bool(profile), has_conflicts=manual)
    nature = profile.get("lesion_nature", "pending")
    stage = profile.get("management_stage") or ""
    nature_label = NATURE.get(nature or "pending", "待医生复核")
    stage_label = STAGE.get(stage, "待确认")
    planned = select(followup_plan).where(p.patient_id == pid, p.status == "planned")
    count = await conn.scalar(select(func.count()).select_from(planned.subquery()))
    visits = await conn.scalar(select(func.count()).select_from(encounter).where(encounter.c.patient_id == pid))
    result.facts = {"病变性质": nature_label, "管理阶段": stage_label,
                    "需人工复核": manual and not patient, "档案已建立": bool(profile), "已有随访计划": bool(count),
                    "医生说明标题": guidance.headline, "医生说明摘要": guidance.summary}
    if not patient:
        result.cite("patient", pid, "age sex is_simulated", "基本信息")
        result.lines.append(f"模拟患者，年龄 {person.age}，性别 {person.sex}")
        conflicts(result, pid, warnings)
        if (await latest_assessment(conn, pid))[1]:
            result.flags.append("triage_overridden")
        if nature == "malignant" and (profile.get("pcr_response") == "pending"
                                      or profile.get("recurrence_risk_level") in (None, "unknown")):
            result.flags.append("malignant_incomplete")
    if patient and manual:
        result.flags.append("待医生确认")
    if not profile:
        result.flags.append("profile_missing")
        result.lines.append("当前记录中没有已签发的临床档案")
    else:
        if patient:
            result.lines.append(f"当前状态：{guidance.headline}")
            result.cite("patient_guidance", pid, "patient_guidance.headline patient_guidance.summary", "医生说明", profile["updated_at"])
        else:
            fields = "lesion_nature management_stage recurrence_risk_level"
            result.lines.append(f"档案记录显示：{nature_label}，{stage_label}")
            result.lines.append("复发风险等级：" + (profile.get("recurrence_risk_level") or "未记录"))
            result.cite("breast_clinical_profile", pid, fields, "临床档案", profile["updated_at"])
    if nature in ("benign", "malignant") and stage.startswith(("stage2", "stage3")) and not count:
        result.flags.append("missing_followup_plan")
    result.lines.append(f"就诊 {visits} 次，待完成随访 {count} 项")
    for plan in (await conn.execute(planned.order_by(p.scheduled_at, p.id).limit(1))).mappings():
        result.cite("followup_plan", plan.id, "scheduled_at status", "待完成随访", plan.scheduled_at)
    for event in await events(conn, pid, patient, limit=1):
        result.lines.append(f"最近记录：{title(event, patient)}")
        result.cite("breast_workflow_event", event.id, "kind title created_at", "最近记录", event.created_at)
    return result


async def get_clinical_profile(conn, actor, person, question):
    pid = person.id
    result = Result(PROFILE, ["profile"])
    profile = dict(await profile_with_birads(conn, pid) or {})
    warnings, manual = evaluate_clinical_conflicts(profile)
    result.meta.update(has_conflict=bool(warnings), birads_present=bool(profile.get("birads")),
                       birads_reviewed=bool(profile.get("birads")))
    if actor.role == "patient":
        g = build_patient_guidance(profile, is_initialized=bool(profile), has_conflicts=manual)
        result.lines = ["已由医生复核" if profile else "待医生复核", g.headline, g.summary, *g.checklist]
        result.cite("patient_guidance", pid, "patient_guidance.headline patient_guidance.summary patient_guidance.checklist", "医生说明")
        return result
    result.tabs.append("screening")
    if profile:
        fields = f"lesion_nature management_stage {MARKERS} recurrence_risk_score recurrence_risk_level clinical_summary updated_at"
        result.describe(profile, fields, "档案记录显示")
        result.cite("breast_clinical_profile", pid, fields, "临床档案", profile["updated_at"])
        conflicts(result, pid, warnings)
        if profile.get("birads"):
            review = await conn.scalar(select(e.id).where(e.patient_id == pid, e.kind == "review",
                e.created_at == profile["updated_at"], e.author_id == profile["updated_by"],
                e.detail["clinical_profile"]["birads"].as_string() == profile["birads"]).order_by(e.id).limit(1))
            result.meta["birads_reviewed"] = bool(review)
            if review:
                result.lines.append("医生复核 BI-RADS：" + profile["birads"])
                result.cite("breast_workflow_event", review, "detail.clinical_profile.birads", "医生复核")
    return result


async def get_pathology_review(conn, actor, person, question):
    result = Result(PATHOLOGY, ["reports"])
    reviews = await events(conn, person.id, False, {"review"}, 1)
    result.meta["pathology_reviewed"] = bool(reviews)
    if not reviews:
        result.lines.append("当前记录中没有病理复核事件")
    for event in reviews:
        result.describe(event_detail(event).get("clinical_profile") or {}, MARKERS, "医生复核记录")
        result.describe(event_detail(event), "notes", str(event.created_at))
        fields = ["detail.clinical_profile." + k for k in MARKERS.split()] + ["detail.notes", "created_at"]
        result.cite("breast_workflow_event", event.id, fields, "复核记录", event.created_at)
    for event in await events(conn, person.id, False, {"document"}, 20-len(reviews)):
        result.describe(event_detail(event), "filename notes", event.title)
        result.cite("breast_workflow_event", event.id, "detail.filename detail.notes title created_at", "报告附件", event.created_at)
    profile = await profile_with_birads(conn, person.id)
    if profile:
        result.describe(profile, "molecular_subtype pcr_response", "当前档案")
        result.cite("breast_clinical_profile", person.id, "molecular_subtype pcr_response", "分型记录")
    return result


async def get_triage_status(conn, actor, person, question):
    result = Result(TRIAGE, ["screening"])
    assessment, override = await latest_assessment(conn, person.id)
    v, t = encounter.c, ai_task.c
    visits = select(v.id).where(v.patient_id == person.id)
    tasks = await rows(conn, select(t.id, t.status, t.error_code, t.finished_at).where(
        t.task_type == "triage_support", t.encounter_id.in_(visits)), t.created_at, 1)
    visit = select(encounter).where(v.patient_id == person.id)
    if assessment:
        visit = visit.where(v.id == assessment.encounter_id)
    else:
        result.lines.append("当前记录中没有分诊评估")
    for row, source, fields, label in [
        (assessment, "triage_assessment", "level matched_rule rule_version assessed_at", "分诊评估"),
        (override, "triage_override", "level reason_code reviewed_at", "人工调整"),
        (next(iter(tasks), None), "ai_task", "status error_code finished_at", "最近分诊任务"),
        (next(iter(await rows(conn, visit, v.captured_at, 1)), None), "encounter", "status captured_at", "就诊"),
    ]:
        if row:
            result.describe(row, fields, label)
            result.cite(source, row.id, fields, label, row[fields.split()[-1]])
    return result


async def get_followup_status(conn, actor, person, question):
    patient = actor.role == "patient"
    result = Result(FOLLOWUP, [follow_tab(actor)])
    query = select(followup_plan).where(p.patient_id == person.id)
    if UPCOMING.search(compact(question)):
        # Select before limiting so the nearest scheduled visit cannot be truncated.
        cutoff = now()
        upcoming = (p.status == "planned") & (p.scheduled_at >= cutoff)
        query = query.order_by(upcoming.desc(), case((upcoming, p.scheduled_at)).asc(),
                               p.scheduled_at.desc(), p.id.asc()).limit(50)
        plans = (await conn.execute(query)).mappings().all()
        if plans and (plans[0].status != "planned" or plans[0].scheduled_at < cutoff):
            result.lines.append("当前未查到未来待完成的随访，以下为已有记录。")
    else:
        plans = await rows(conn, query, p.scheduled_at, 50)
    if "取消" in question and "取消" not in risk_text(question):
        result.lines.append("随访计划只记录待完成或已完成，无法据此确认预约是否取消。请核对预约记录。")
    if not plans:
        result.lines.append("当前记录中没有随访计划")
    for plan in plans:
        fields = "scheduled_at status completed_at followup_type"
        result.lines.append(f"{plan.scheduled_at.isoformat()} " + ("已完成" if plan.status == "completed" else "待完成"))
        if not patient:
            fields += " lesion_nature recurrence_risk_level summary"
            result.describe(plan, fields, "随访计划")
        result.cite("followup_plan", plan.id, fields, "随访计划", plan.scheduled_at)
    for event in await events(conn, person.id, patient, FOLLOW_KINDS):
        if event.kind.startswith("appointment"):
            result.tabs.append("appointments")
        if patient:
            result.lines.append(title(event, True))
        else:
            result.describe(event_detail(event), "date notes", event.kind)
        result.cite("breast_workflow_event", event.id, "title" if patient else "kind detail.date detail.notes",
                    "随访动态", event.created_at)
    return result


async def get_care_timeline(conn, actor, person, question):
    patient = actor.role == "patient"
    result = Result(TIMELINE, ["timeline"])
    v, i = encounter.c, image.c
    visits = select(encounter).where(v.patient_id == person.id)
    images = select(i.id, i.capture_time, i.quality_status, i.source, i.anatomical_site).where(
        i.encounter_id.in_(select(v.id).where(v.patient_id == person.id)))
    entries = []
    for visit in await rows(conn, visits, v.captured_at, 10):
        fields = "captured_at status" + ("" if patient else " location_code")
        entries.append((visit.captured_at, visit.id, "就诊 " + visit.status + ("" if patient else " " + (visit.location_code or ""))))
        result.cite("encounter", visit.id, fields, "就诊", visit.captured_at)
    for img in await rows(conn, images, i.capture_time):
        fields = "capture_time quality_status" + ("" if patient else " source anatomical_site")
        entries.append((img.capture_time, img.id, "影像 " + img.quality_status + ("" if patient else f" {img.source} {img.anatomical_site or ''}")))
        result.cite("image", img.id, fields, "影像", img.capture_time)
        result.tabs.append("reports")
    for event in await events(conn, person.id, patient):
        fields = "kind title " + ("created_at" if patient else "detail.notes")
        notes = "" if patient else str(event_detail(event).get("notes") or "")[:200]
        entries.append((event.created_at, event.id, title(event, patient) + " " + notes))
        result.cite("breast_workflow_event", event.id, fields, "流程记录", event.created_at)
        if event.kind == "document":
            result.tabs.append("reports")
    result.lines = [f"{at.isoformat()} {text}" for at, _, text in sorted(entries, reverse=True)]
    if not patient:
        marks = await conn.scalar(select(func.count()).select_from(workflow_event).where(e.patient_id == person.id, e.kind == "wsi_mark"))
        if marks:
            result.lines.append(f"切片标注 {marks} 条")
            result.tabs.append("viewer")
    return result


TOOLS = {fn.__name__: fn for fn in (get_patient_overview, get_clinical_profile, get_pathology_review,
                                    get_triage_status, get_followup_status, get_care_timeline)}


KB_TOOL = "search_knowledge_base"


async def search_knowledge_base(actor, question, limit=5, query_mode="kb", kb_doc_ids=None):
    from ..breast_kb import service

    hits = await service.search_hits(actor, question, limit, use_cache=True, query_mode=query_mode, kb_doc_ids=kb_doc_ids)
    if actor.role == "patient":
        # Filter before building both citations and the deterministic fallback.
        hits = [hit for hit in hits if not unsafe_patient_kb(
            f"{hit.title}。{hit.locator}。{hit.snippet}")]
    result = Result(KB_TOOL, [], facts={"hits": hits})
    for hit in hits:
        result.lines.append(f"《{hit.title}》{hit.locator}：{hit.snippet}")
        result.citations.append(AgentCitation(
            id="", tool=KB_TOOL, source_type="kb_chunk", source_id=hit.chunk_id,
            fields=["chunk_id", "doc_id", "locator"], label=f"《{hit.title[:60]}》{hit.locator}",
            excerpt=hit.snippet[:500], locator=hit.locator, kb_scope=hit.scope, doc_id=str(hit.doc_id),
            source_url=hit.source_url if (hit.source_url or "").lower().startswith(("https://", "http://")) else None))
    return result


KB_TOOLS = {KB_TOOL: search_knowledge_base}
