"""Rank static follow-up questions without exposing memory or record text."""
import asyncio
import re

from ..breast_kb.phi_guard import scan_kb_phi
from ..breast_memory.specialty import practices
from ..domain import Problem
from .guardrails import JARGON, compact

_STAFF = (
    ("随访", "核对随访待办与预约状态"),
    ("病理|复核|HER2", "核对病理复核与报告一致性"),
    ("分诊", "核对分诊状态与改判记录"),
    ("时间线|缺失|缺口", "梳理当前时间线与待补资料"),
    ("知识库|指南|科普", "查询相关医护知识库规范"),
)
_PATIENT = (
    ("随访|复查", "下次复查前需要准备哪些资料？"),
    ("报告|检查", "查看已有的检查说明和提醒"),
    ("预约|就诊", "近期有哪些就诊安排？"),
    ("饮食|康复|护理|科普", "还有哪些术后康复和生活护理科普？"),
)
_PATIENT_BLOCK = re.compile(
    JARGON + r"|复核|分诊|病理|分型|免疫组化|Ki-?67|三阴|受体|复发风险|pCR|TNM|BRCA",
    re.I,
)


def _evidence(patient, probe, results, kb):
    sources = [s for s in (probe, *results) if s is not None]
    flags = {flag for s in sources for flag in s.flags}
    conflict = "has_conflict" in flags or any(s.meta.get("has_conflict") for s in sources)
    if patient:
        if conflict or "待医生确认" in flags:
            yield "哪些信息需要下次就诊时向医生确认？"
        if "missing_followup_plan" in flags:
            yield "如何向医生确认接下来的随访安排？"
        if "profile_missing" in flags:
            yield "目前有哪些已记录的检查和提醒？"
        if kb and kb.citations:
            yield "结合这份科普，下次复查可以问医生哪些问题？"
    else:
        if "triage_overridden" in flags:
            yield "核对分诊改判原因与最新依据"
        if conflict or "malignant_incomplete" in flags or any(
            re.search(r"patholog|her-?2|病理", flag, re.I) for flag in flags
        ):
            yield "核对病理与分型复核记录"
        if "missing_followup_plan" in flags:
            yield "检查是否需要补建随访计划"
        if "profile_missing" in flags:
            yield "按时间线梳理已有检查记录"
        if kb and kb.citations:
            yield "总结上述知识库资料中的核心核对要点"


async def _memory(actor, patient, profile):
    try:
        from ..breast_memory import service as memory_service

        if not memory_service.enabled():
            return []
        focus = profile.prompt_focus if profile else ("随访复查与就诊准备" if patient else "随访病理分诊复核")
        page = await asyncio.to_thread(memory_service.listing, actor, query=focus, limit=5)
        templates = _PATIENT if patient else _STAFF
        matches = []
        for item in page["items"]:
            text = " ".join([item["content"], *item.get("tags", [])])
            matches.extend(prompt for pattern, prompt in templates if re.search(pattern, text, re.I))
        return matches
    except Exception:
        return []


def _key(text):
    return re.sub(r"[?。.,!:]", "", compact(text).lower())


async def suggest_prompts(actor, data, response, probe, results, kb, profile) -> list[str]:
    if response.mode == "refusal" or getattr(getattr(response, "guardrail", None), "decision", None) == "refuse":
        return []
    patient = actor.role == "patient"
    defaults = (("下一步随访有哪些待办？", "最近有哪些检查说明？", "如何准备下次复查资料？") if patient else
                ("当前最需要关注哪些待核对事项？", "随访计划是否完整？", "梳理当前病例时间线"))
    seen = {_key(data.question)}
    candidates = []

    def add(items):
        for prompt in items:
            prompt = prompt.strip()
            key = _key(prompt)
            if not key or key in seen or not 1 <= len(prompt) <= 60:
                continue
            if patient and _PATIENT_BLOCK.search(compact(prompt)):
                continue
            try:
                scan_kb_phi(prompt)
            except Problem:
                continue
            seen.add(key)
            candidates.append(prompt)
            if len(candidates) == 3:
                break

    add(_evidence(patient, probe, results, kb))
    tab = getattr(profile, "workspace_tab", None)
    if tab and len(candidates) < 3 and data.query_mode != "kb":
        add(p.followup for p in practices(actor.role, tab)[:1])
    if len(candidates) < 3:
        add(await _memory(actor, patient, profile))
    if len(candidates) < 3:
        add((*profile.quick_questions, *defaults) if profile else defaults)
    return candidates[:3]
