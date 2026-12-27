"""Evidence checks and public, template-only stage summaries."""
import re

from . import router_model
from .guardrails import CLINICAL, REFUSALS, compact, visible, risk_text, unsafe_patient_kb
from .contracts import ReasoningStep
from .tools import PATHOLOGY, PROFILE, STAFF_ONLY


def analyze_query(data, classify):
    question = visible(data.question)
    hard = classify(data.question)
    if hard:
        return hard, {}
    normalized = risk_text(question)
    analysis = router_model.analyze(question if normalized == compact(question) else normalized,
                                    data.intent == "auto")
    return analysis.get("code"), analysis


def plan_evidence(data, patient, flags, analysis, plan):
    tools = plan(data.question, data.intent, patient, flags)
    if tools:
        return tools
    return router_model.route_intent(data.question, data.query_mode, patient, flags, tools, analysis) or []


def execute_and_crosscheck(probe, results, kb, analysis, fallback):
    cal = analysis.get("calibration", router_model.CAL)
    flags = probe.flags if probe and results else []
    checks = []
    if probe and results:
        checks.extend([
            (probe.meta.get("has_conflict") or probe.facts.get("需人工复核") or "待医生确认" in flags,
             "档案存在待医生确认的信息"),
            ("missing_followup_plan" in flags, "尚未记录随访计划"),
            ("profile_missing" in flags or not probe.facts.get("档案已建立"), "尚无已签发的临床档案"),
            (any((r.name == PATHOLOGY and not r.meta.get("pathology_reviewed")) or
                 (r.meta.get("birads_present") and not r.meta.get("birads_reviewed"))
                 for r in [probe,*results]), "复核记录不完整"),
        ])
    checks.append((fallback is not None, "已回退规则生成"))
    low = False
    if kb:
        hits = kb.facts["hits"]
        top = hits[0].match_score if hits else None
        second = (hits[1].match_score or 0) if len(hits)>1 else 0
        low = top is not None and top < cal["kb_medium"]
        checks.append((top is None or top < cal["kb_high"] or top-second < cal["kb_margin"],
                       "知识库匹配度一般" if hits else "知识库未找到相关资料"))
    p = analysis.get("pred",{}).get("prob")
    checks.append((p is not None and p < cal["confidence_high"], "问题分类置信度一般"))
    checks.append((any(not r.citations for r in results) or bool(flags), "部分依据仍需核实"))
    return low, [reason for issue,reason in checks if issue]


def synthesize(results, kb, low, issues):
    if issues:
        return ("low" if low else "medium"), issues[0]
    return "high", ("档案与知识库依据已核对" if results and kb else
                    "记录齐全，依据已核对" if results else "知识库匹配度较高")


def _outside_patient_scope(response):
    return any(tool in STAFF_ONLY for tool in response.tools) or any(
        c.tool in STAFF_ONLY or (c.source_type == "kb_chunk" and c.kb_scope != "public")
        or (c.tool == PROFILE and c.source_type != "patient_guidance")
        for c in response.citations)


def self_verify(response, patient, probe=None):
    refs = response.citations
    ids = [c.id for c in refs]
    if response.mode == "refusal":
        return not refs and not response.tools and not response.sections
    if not ids or ids != [f"c{i+1}" for i in range(len(ids))]:
        return False
    if any(cid not in ids for s in response.sections for cid in s.citation_ids):
        return False
    if patient:
        if response.source == "llm" and re.search(CLINICAL, compact(response.answer)):
            return False
        if _outside_patient_scope(response):
            return False
        if response.mode == "kb" or any(c.source_type == "kb_chunk" for c in refs):
            fields = [response.answer]
            fields.extend(getattr(c, key, None) for c in refs for key in ("label", "locator", "excerpt"))
            fields.extend(getattr(s, key, None) for s in response.sections for key in ("title", "body"))
            if any(unsafe_patient_kb(value) for value in fields if value):
                return False
        if PROFILE in response.tools:
            if not probe or not any(c.source_type == "patient_guidance" for c in refs):
                return False
            if response.source == "deterministic" and probe.facts["医生说明摘要"] not in response.answer:
                return False
    return True


def finish(response, data, patient, analysis, results, probe, kb, fallback_answer=None):
    response.router_source = analysis.get("source","legacy")
    valid = self_verify(response, patient, probe)
    if not valid and response.source == "llm" and fallback_answer and fallback_answer.strip():
        response.answer = fallback_answer
        response.source = "deterministic"
        response.fallback_reason = response.fallback_reason or "SELF_VERIFY_LLM_FALLBACK"
        valid = self_verify(response, patient, probe)
    if not valid:
        code = "OUT_OF_SCOPE" if patient and _outside_patient_scope(response) else "UNGROUNDED_REQUEST"
        response.mode = "refusal"
        response.source = "deterministic"
        response.answer = REFUSALS[code]
        response.tools, response.sections, response.citations = [], [], []
        response.navigation, response.suggested_prompts = [], []
        response.guardrail.decision = "refuse"
        response.guardrail.code = code
        response.guardrail.manual_review_required = False
    refused = response.mode == "refusal"
    if refused:
        summaries = ["已识别为需安全处理的请求", "无需继续规划依据", "已停止后续检索", "已返回固定安全提示"]
    else:
        low, issues = execute_and_crosscheck(probe,results,kb,analysis,response.fallback_reason)
        response.confidence, response.confidence_reason = synthesize(results,kb,low,issues)
        kind = {"kb":"知识库","combined":"联合"}.get(data.query_mode,"档案")
        summaries = ["已识别为"+kind+"查询", "已确定可用的依据范围",
                     "已核对依据，仍有待确认信息" if issues else "已核对相关依据", "已整理为当前回答"]
    warning = "回答存在待核实项，请以医生意见为准"
    if not valid:
        response.confidence, response.confidence_reason = "low", warning
    summaries.append("已确认引用与权限范围" if valid else warning)
    steps = ["analyze_query","plan_evidence","execute_and_crosscheck","synthesize","self_verify"]
    statuses = ["done"]*5
    if refused:
        statuses[1:3] = ["skipped"]*2
    if response.fallback_reason:
        statuses[3] = "fallback"
    if not valid:
        statuses[4] = "fallback"
    response.reasoning_trace = [ReasoningStep(step=k,status=s,summary=t)
                                for k,s,t in zip(steps,statuses,summaries)]
    return response
