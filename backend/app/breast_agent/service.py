import asyncio
import os
from copy import deepcopy
from pydantic import ValidationError
import re

from sqlalchemy import select

from ..breast_kb import service as kb_service
from ..db import engine, now, uid
from .guardrails import classify_kb, KB_REFUSALS
from .tools import KB_TOOL
from . import runtime, cache, tool_loop
from .profiles import resolve_profile
from .next_prompts import suggest_prompts
from ..domain import fail, record
from ..schema_v8 import breast_clinical_profile
from . import llm, reasoning
from .contracts import AgentResponse, AgentStatusOut
from .guardrails import classify, REFUSALS, risk_text, compact
from .snapshot import resolve, compute_snapshot
from .tools import OVERVIEW, PROFILE, PATHOLOGY, TRIAGE, FOLLOWUP, TIMELINE, LABELS, STAFF_ONLY, UPCOMING

TABS = dict(profile="临床档案", reports="报告", screening="筛查", followup="随访计划",
            timeline="时间线", viewer="切片", appointments="预约")
PATTERNS = {
    PROFILE: r"分型|受体|(?<![a-z])(?:ER|PR)(?![a-z])|HER2|Ki-?67|三阴|风险等级|病变性质|临床档案",
    PATHOLOGY: "病理|报告|免疫组化|活检|手术标本|复核记录|切片|WSI",
    TRIAGE: "分诊|分流|分级|优先级|复核意见|override",
    FOLLOWUP: "随访|复查|复诊|下一?次|下回|预约|计划|完成|打卡|反馈|回医院|(?:何时|几号|哪天|啥时候).{0,6}去医院",
    TIMELINE: "时间线|最近|历史|记录|就诊|影像|上传|什么时候",
    OVERVIEW: "概况|概览|整体|现在情况|综合|总结|梳理|复核|冲突|资料完整|下一步|怎么办|注意什么|生活|饮食|运动|联系医生"
              "|(?:管理|诊疗|目前|现在|哪个|什么|哪一|哪种)阶段"
              "|(?:结合|根据|参考)(?:我的?|本人).{0,12}(?:复查|随访|复诊).{0,16}(?:规划|间隔|频率)",
}


def plan(question, intent, patient, flags):
    if intent != "auto":
        return [intent]
    question = risk_text(question)
    hits = [key for key, pattern in PATTERNS.items() if re.search(pattern, question, re.I)]
    if FOLLOWUP in hits and TIMELINE in hits and not re.search("时间线|历史|记录|影像|上传|上次|之前|就诊|最近", question):
        hits.remove(TIMELINE)
    return _plan_from_hits(hits, patient, flags)


def _plan_from_hits(hits, patient, flags):
    if not hits:
        return []
    if patient:
        hits = list(dict.fromkeys(PROFILE if h in STAFF_ONLY else h for h in hits))
    if len(hits) == 1 and (hits[0] in (TIMELINE, FOLLOWUP) or (not flags and hits[0] != OVERVIEW)):
        return hits
    background = [OVERVIEW, PROFILE, FOLLOWUP]
    if patient:
        return background
    # Reserve slots for explicit matches, then emit the established section order.
    fallback = [TRIAGE] if "triage_overridden" in flags else []
    selected = list(dict.fromkeys([*hits, *background, *fallback]))[:4]
    return [name for name in background if name in selected] + [
        name for name in selected if name not in background
    ]


def disclaimer(patient):
    if patient:
        return "仅整理您的已保存记录，不提供诊断或用药建议；如有不适请及时联系医生或就医。"
    return "仅整理已保存的科研演示记录，不提供诊断、处方或治疗建议；请以医生复核为准。"


async def status(actor, patient_id):
    patient = actor.role == "patient"
    configured = bool(llm.config())
    enabled, count, kb_llm = await kb_service.status_for(actor)
    info = AgentStatusOut(kb_enabled=enabled, kb_doc_count=count, kb_llm_enabled=kb_llm,
                          mode="llm_enhanced" if configured else "deterministic",
                          llm_configured=configured, disclaimer=disclaimer(patient),
                          tools=[dict(name=s.name, label=s.label, roles=list(s.roles))
                                 for s in runtime.TOOL_SPECS if s.name in LABELS and actor.role in s.roles])
    if patient or patient_id:
        async with engine.connect() as conn:
            person = await resolve(conn, actor, patient_id)
            initialized = await conn.scalar(select(breast_clinical_profile.c.patient_id).where(
                breast_clinical_profile.c.patient_id == person.id))
            return AgentStatusOut(**(info.model_dump() | dict(patient_id=person.id,
                snapshot_id=await compute_snapshot(conn, person.id), is_initialized=bool(initialized),
                review_status="clinician_signed" if initialized else "pending_review")))
    return info


def compose(results, probe, patient):
    sections, citations, tabs = {}, [], {}
    multi = len(results) > 1
    titles = {OVERVIEW: "当前记录", FOLLOWUP: "随访与待办"}
    for result in results:
        name = result.name
        title = titles.get(name, "临床依据") if multi else LABELS[name]
        section = sections.setdefault(title, dict(title=title, body="", citation_ids=[]))
        body = "\n".join(result.lines) or "当前记录中没有" + LABELS[name]
        section["body"] = (section["body"] + "\n" + body).strip()
        for citation in result.citations:
            citation.id = f"c{len(citations)+1}"
            citations.append(citation)
            section["citation_ids"].append(citation.id)
        for tab in result.tabs:
            tabs[tab] = dict(tab=tab, label=TABS[tab])
    manual = probe.facts["需人工复核"]
    if multi or manual:
        title = "待医生确认" if patient else "需人工复核 / 资料缺口"
        body = ("待医生确认" if probe.flags else "请以医生说明为准") if patient else (
            "、".join(probe.flags) or "当前记录未触发复核规则")
        sections[title] = dict(title=title, body=body,
                               citation_ids=[c.id for c in citations if c.source_type == "derived_conflict"])
    if multi:
        sections["建议查看"] = dict(title="建议查看", body="、".join(TABS[t] for t in tabs))
    if patient and "临床依据" in sections:
        answer = probe.facts["医生说明摘要"]
    else:
        answer = next(iter(sections.values()))["body"][:500]
    if manual:
        answer += "。档案存在冲突，需人工复核。"
    return answer, list(sections.values()), citations, list(tabs.values())


async def recheck(conn, pid, snapshot):
    if conn.closed:  # The optional selector released the initial read connection.
        async with engine.connect() as fresh:
            conn_snapshot = await compute_snapshot(fresh, pid)
    else:
        conn_snapshot = await compute_snapshot(conn, pid)
    if conn_snapshot != snapshot:
        fail(409, "AGENT_SNAPSHOT_CHANGED", "查询期间档案已更新")


async def _rewrite_context(actor, profile, *, kb=False):
    if not profile:
        return {}
    hints = []
    options = {}
    if (llm.kb_config if kb else llm.config)():
        try:
            from ..breast_memory import service as memory_service
            if not memory_service.enabled():
                return dict(role=actor.role, workspace_tab=profile.workspace_tab, memory_hints=[])
            prefs = await asyncio.to_thread(memory_service.preferences, actor)
            if prefs.model_dump(exclude_defaults=True):
                options["preferences"] = prefs
            # Match the static workspace topic without sending any patient text.
            recalled = await memory_service.recall_hints(actor, profile.prompt_focus,
                                                         workspace_tab=profile.workspace_tab, limit=3)
            hints = [h for h in recalled[:3] if isinstance(h, str) and 0 < len(h) <= 300]
        except Exception:
            pass
    return dict(role=actor.role, workspace_tab=profile.workspace_tab, memory_hints=hints, **options)


async def _evidence(conn, actor, person, snapshot, data, analysis, profile):
    patient = actor.role == "patient"
    key = cache.patient_key(actor.role, actor.id, person.id, snapshot, data.intent, data.query_mode,
                            data.question, os.getenv("AGENT_ROUTER_MODE", "hybrid"),
                            profile.workspace_tab if profile else None, tool_loop.signature() if profile else None)
    cached = cache.cache_get(key)
    if cached:
        probe, results, stage = cached
        runtime.validate_stage1_plan(stage, actor, patient_context=True)
        auto_kb = bool(profile and results) and tool_loop.wants_kb(
            data.query_mode, tool_loop.call_count(results, data.query_mode), len(results) - len(stage.tools))
        return probe, results, None, auto_kb

    args = conn, actor, person, data.question
    probe = await runtime.execute_tool(OVERVIEW, *args)
    names = reasoning.plan_evidence(data, patient, probe.flags, analysis, plan)
    source = ("explicit" if data.intent != "auto" else "none" if not names else
              "regex" if plan(data.question, data.intent, patient, probe.flags) else "hybrid")
    try:
        stage = runtime.Stage1Plan(tools=tuple(names), kb=data.query_mode == "combined", source=source)
    except (ValidationError, TypeError):
        fail(422, "AGENT_INVALID_PLAN", "工具计划无效")
    runtime.validate_stage1_plan(stage, actor, patient_context=True)
    # The probe is already executed. Combined mode also always runs one KB search.
    budget = tool_loop.LIMITS.max_tool_calls - int(stage.kb) - int(OVERVIEW not in stage.tools)
    if len(stage.tools) > budget:
        stage = runtime.Stage1Plan(tools=stage.tools[:budget], kb=stage.kb, source=source)
        runtime.validate_stage1_plan(stage, actor, patient_context=True)
    results = [probe if name == OVERVIEW else await runtime.execute_tool(name, *args) for name in stage.tools]
    auto_kb = False
    if profile and results:
        auto_kb = await tool_loop.run_loop(conn, actor, person, data, profile, probe, results)
        if not patient:
            priority = {name: i for i, name in enumerate(profile.section_priority)}
            results.sort(key=lambda result: priority.get(result.name, len(priority)))
    # compose mutates citation IDs. Publish pristine evidence only after successful audit.
    pending = None
    time_sensitive = any(r.name == FOLLOWUP for r in results) and UPCOMING.search(compact(data.question))
    if results and not time_sensitive and os.getenv("AGENT_CACHE_ENABLED", "1") == "1":
        pending = key, deepcopy((probe, results, stage))
    return probe, results, pending, auto_kb


def _audit_result(final):
    return dict(outcome="refused" if final.mode == "refusal" else "answered",
                mode=final.mode, tools=final.tools, source=final.source, fallback_reason=final.fallback_reason,
                refusal_code=final.guardrail.code, citation_count=len(final.citations), llm_used=final.source == "llm")


async def query(actor, data):
    if data.query_mode in ("kb", "combined"):
        return await query_kb(actor, data)
    patient = actor.role == "patient"
    runtime.preflight(actor, data, patient_context=True)
    profile = resolve_profile(actor.role, data.workspace_tab)
    pending = kb = None
    async with engine.connect() as conn:
        person, snapshot = await runtime.resolve_stage1(conn, actor, data, patient_context=True,
                                                        snapshot_fn=compute_snapshot)
        pid = person.id
        code, analysis = reasoning.analyze_query(data, classify)
        probe = None
        results = []
        if not code:
            probe, results, pending, auto_kb = await _evidence(conn, actor, person, snapshot, data, analysis, profile)
            if not results:
                code = "OUT_OF_SCOPE"
        await recheck(conn, pid, snapshot)

    answer, sections, citations, navigation = REFUSALS.get(code), [], [], []
    enhanced = fallback = None
    if not code:
        answer, sections, citations, navigation = compose(results, probe, patient)
        if auto_kb and not kb_service.disabled() and not classify_kb(data.question):
            kb = await _search_kb(actor, data)
        if kb and kb.citations:
            answer = _append_kb(kb, patient, answer, sections, citations)
        else:
            facts = llm.patient_facts(probe.facts) if patient else probe.facts
            enhanced, fallback = await llm.rewrite(data.question, facts, patient,
                                                   **await _rewrite_context(actor, profile))
    tools = [r.name for r in results]
    if kb and kb.citations:
        tools.append(KB_TOOL)
    response = AgentResponse(
        request_id=data.request_id, patient_id=pid, snapshot_id=snapshot,
        mode="refusal" if code else "multi_tool" if len(tools) > 1 else "single_tool",
        tools=tools, source="llm" if enhanced else "deterministic",
        fallback_reason=fallback, answer=enhanced or answer, sections=sections, citations=citations,
        navigation=navigation, guardrail=dict(decision="refuse" if code else "pass", code=code,
            manual_review_required=False if code else probe.facts["需人工复核"]),
        disclaimer=disclaimer(patient) + (KB_DISCLAIMER if KB_TOOL in tools else ""), generated_at=now())
    final = reasoning.finish(response, data, patient, analysis, results, probe, kb, fallback_answer=answer)
    final.suggested_prompts = await suggest_prompts(actor, data, final, probe, results, kb, profile)
    async with engine.begin() as conn:
        await recheck(conn, pid, snapshot)
        await record(conn, actor, "agent_query", "patient", pid,
                     request_id=data.request_id, snapshot_id=snapshot, **_audit_result(final))
    if pending and final.mode != "refusal":
        cache.cache_set(*pending)
    return final


KB_DISCLAIMER = "知识库内容仅供健康科普与专业参考，不替代医生面诊；请勿上传患者个人隐私信息。"


def compose_kb(result, patient, offset=0):
    for i, citation in enumerate(result.citations, offset+1):
        citation.id = f"c{i}"
    ids = [c.id for c in result.citations]
    body = "\n".join(f"[{cid}] {line}" for cid, line in zip(ids, result.lines))
    section = dict(title="知识库摘录", body=body, citation_ids=ids)
    return "根据知识库资料："+result.lines[0][:300], [section], result.citations, []


async def _search_kb(actor, data):
    stage = runtime.Stage1Plan(tools=(KB_TOOL,), kb=True, source="explicit")
    runtime.validate_stage1_plan(stage, actor, patient_context=False)
    return await runtime.execute_tool(KB_TOOL, None, actor, None, data.question,
                                      query_mode=data.query_mode, kb_doc_ids=data.kb_doc_ids)


def _append_kb(kb, patient, answer, sections, citations):
    summary, extra, refs, _ = compose_kb(kb, patient, len(citations))
    sections.extend(extra)
    citations.extend(refs)
    return answer + " 另附知识库参考摘录，详见依据明细。" if answer is not None else summary


async def query_kb(actor, data):
    profile = resolve_profile(actor.role, data.workspace_tab)
    runtime.preflight(actor, data, patient_context=data.query_mode == "combined")
    pending = None
    kb_service.require_enabled()
    patient = actor.role == "patient"
    combined = data.query_mode == "combined"
    pid = snapshot = probe = enhanced = fallback = None
    results = []

    def combined_guard(question):
        kb_code = classify_kb(question)
        if kb_code:
            return kb_code
        code = classify(question)
        return None if code == "UNGROUNDED_REQUEST" else code

    code, analysis = reasoning.analyze_query(data, combined_guard if combined else classify_kb)
    kb = None
    if combined:
        async with engine.connect() as conn:
            person, snapshot = await runtime.resolve_stage1(conn, actor, data, patient_context=True,
                                                            snapshot_fn=compute_snapshot)
            pid = person.id
            if not code:
                probe, results, pending, _ = await _evidence(conn, actor, person, snapshot, data, analysis, profile)
            await recheck(conn, pid, snapshot)

    tools = [r.name for r in results]
    answer, sections, citations, navigation = None, [], [], []
    hit_count = 0
    if results:
        answer, sections, citations, navigation = compose(results, probe, patient)
    if not code:
        kb = await _search_kb(actor, data)
        hit_count = len(kb.citations)
        if hit_count:
            tools.append(KB_TOOL)
            answer = _append_kb(kb, patient, answer, sections, citations)
            if not combined:
                enhanced, fallback = await llm.rewrite_kb(data.question, kb.facts["hits"], patient,
                                                          **await _rewrite_context(actor, profile, kb=True))
        elif not results:
            code = "KB_NO_RESULTS"

    mode = "refusal" if code else "kb" if not results else "multi_tool" if len(tools) > 1 else "single_tool"
    response = AgentResponse(
        request_id=data.request_id, patient_id=pid, snapshot_id=snapshot, mode=mode, tools=tools,
        source="llm" if enhanced else "deterministic", fallback_reason=fallback,
        answer=KB_REFUSALS[code] if code else enhanced or answer, sections=sections, citations=citations,
        navigation=navigation, guardrail=dict(decision="refuse" if code else "pass", code=code,
            manual_review_required=bool(results and probe.facts["需人工复核"])),
        disclaimer=(disclaimer(patient) if results else "")+KB_DISCLAIMER, generated_at=now())
    final = reasoning.finish(response, data, patient, analysis, results, probe, kb, fallback_answer=answer)
    details = dict(request_id=data.request_id, query_mode=data.query_mode, kb_hit_count=hit_count,
                   **_audit_result(final))
    final.suggested_prompts = await suggest_prompts(actor, data, final, probe, results, kb, profile)
    async with engine.begin() as conn:
        if combined:
            await recheck(conn, pid, snapshot)
            details["snapshot_id"] = snapshot
        await record(conn, actor, "agent_query", "patient" if combined else "knowledge_base",
                     pid if combined else uid(), **details)
    if pending and final.mode != "refusal":
        cache.cache_set(*pending)
    return final
