"""Static workspace context. Only the authenticated role determines access."""
from types import MappingProxyType
from typing import Literal

from .contracts import Role, Strict, ToolName
from .tools import FOLLOWUP, KB_TOOL, OVERVIEW, PATHOLOGY, PROFILE, STAFF_ONLY, TIMELINE, TRIAGE


class WorkspaceProfile(Strict, frozen=True):
    role: Role
    workspace_tab: str | None
    label: str
    prompt_focus: str
    preferred_tools: tuple[ToolName, ...]
    default_query_mode: Literal["patient", "kb", "combined"]
    section_priority: tuple[ToolName, ...]
    quick_questions: tuple[str, ...]
    allowed_banks: tuple[str, ...]


ROLE_LENS = MappingProxyType({
    "patient": "用通俗语言解释，不使用术语、内部工具名或内部评估信息。",
    "screener": "核对资料完整性、分诊与报告的一致性。",
    "clinician": "按多学科复核需要梳理证据冲突、病理复核缺口与随访计划。",
    "admin": "聚焦流程治理和审计，不提供临床建议。",
})
_COMMON = ("workspace", "profile", "screening", "reports", "timeline", "messages", "notifications", "account")
_PATIENT = _COMMON + ("treatment", "followup", "appointments", "education")
_STAFF = _PATIENT + ("patients",)
TABS = MappingProxyType(dict(patient=_PATIENT, screener=_COMMON, clinician=_STAFF, admin=_STAFF))
_ALIASES = dict(viewer="screening", ocr="screening", stage2="treatment", stage3="followup")
_SUMMARY = (OVERVIEW, PROFILE, FOLLOWUP, TIMELINE)
_TASKS = (OVERVIEW, FOLLOWUP, TIMELINE)
_TEMPLATES = {
    "workspace": ("概览", "当前状态、资料缺口与下一步", _SUMMARY, ("随访计划是否完整？", "有哪些资料缺口？")),
    "patients": ("患者管理", "当前状态与资料缺口", _SUMMARY, ("综合梳理当前病例", "哪些资料待复核？")),
    "profile": ("健康档案", "完整性与冲突", (PROFILE, OVERVIEW), ("核对档案资料完整性", "哪些字段待复核？")),
    "screening": ("检查与评估", "分诊、BI-RADS 与复核状态", (OVERVIEW, PROFILE, TRIAGE, PATHOLOGY, TIMELINE),
                  ("分诊与复核状态如何？", "哪些检查待复核？")),
    "reports": ("检查报告", "病理与免疫组化复核", (PATHOLOGY, PROFILE, TIMELINE),
                ("病理复核记录有哪些？", "报告与档案是否一致？")),
    "treatment": ("诊疗管理", "诊疗阶段、计划与时间线", (PROFILE, FOLLOWUP, TIMELINE, OVERVIEW),
                  ("当前临床档案中的诊疗阶段", "治疗相关计划有哪些？")),
    "followup": ("随访与康复", "计划、预约与逾期待办", (FOLLOWUP, OVERVIEW, TIMELINE, PROFILE),
                 ("随访计划是否完整？", "下次复查安排")),
    "timeline": ("诊疗时间线", "按时间梳理记录", (TIMELINE, OVERVIEW, FOLLOWUP), ("最近发生了什么？",)),
    "appointments": ("就诊安排", "即将到来的就诊", (FOLLOWUP, TIMELINE, OVERVIEW), ("有哪些预约？",)),
    "messages": ("医患沟通", "沟通准备", _TASKS, ("联系医生前需要准备什么？",)),
    "education": ("健康科普", "仅依据公开科普资料", (KB_TOOL,), ("术后随访注意事项？", "BI-RADS 是什么？")),
    "notifications": ("消息通知", "待办和提醒", _TASKS, ("随访有哪些待办？",)),
    "account": ("个人中心", "隐私保护与帮助", (), ("如何保护隐私？",)),
}


def _make(role, tab):
    label, focus, tools, questions = _TEMPLATES[tab]
    banks = (f"playbook:{role}", "shared_clinical_playbook", f"actor:{role}:<actor_id>")
    if role == "patient":
        banks = ("public_education",)
        tools = tuple(t for t in tools if t not in STAFF_ONLY)
        if tab == "workspace":
            questions = ("我的下一步是什么？", "我的随访安排", "最近有哪些记录？")
        elif tab == "reports":
            tools = (PROFILE, FOLLOWUP, TIMELINE)
            focus, questions = "报告说明与复查安排", ("报告有哪些医生说明？", "下次复查安排")
        elif tab == "screening":
            focus, questions = "检查记录和待确认事项", ("哪些检查待医生复核？",)
    mode = {"education": "kb", "reports": "combined"}.get(tab, "patient")
    return WorkspaceProfile(role=role, workspace_tab=tab, label=label, prompt_focus="重点关注" + focus + "。",
                            preferred_tools=tools, default_query_mode=mode, section_priority=tools,
                            quick_questions=questions, allowed_banks=banks)


_REGISTRY = {(role, tab): _make(role, tab) for role, tabs in TABS.items() for tab in tabs}


def resolve_profile(role, tab) -> WorkspaceProfile | None:
    tab = (tab or "").strip()
    if role != "patient":
        tab = _ALIASES.get(tab, tab)
    return _REGISTRY.get((role, tab))
