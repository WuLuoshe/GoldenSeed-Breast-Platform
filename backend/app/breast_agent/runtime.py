from typing import Literal

from ..domain import fail
from .contracts import Role, SourceType, Strict, ToolName
from .snapshot import resolve, compute_snapshot
from .tools import (FOLLOWUP, KB_TOOL, KB_TOOLS, LABELS, OVERVIEW, PATHOLOGY, PROFILE,
                    STAFF_ONLY, TIMELINE, TOOLS, TRIAGE)


class ToolSpec(Strict, frozen=True, strict=True):
    name: ToolName
    label: str
    roles: tuple[Role, ...]
    tables: tuple[str, ...]
    patient_sources: tuple[SourceType, ...]
    patient_kb_scopes: tuple[Literal["public"], ...] = ()
    read_only: Literal[True] = True


class Stage1Plan(Strict, frozen=True, strict=True):
    tools: tuple[ToolName, ...]
    kb: bool
    source: Literal["explicit", "regex", "hybrid", "none"]


_STAFF = ("screener", "clinician", "admin")
_POLICY = {
    OVERVIEW: ("patient breast_clinical_profile followup_plan encounter breast_workflow_event triage_assessment triage_override",
               "patient_guidance followup_plan breast_workflow_event"),
    PROFILE: ("breast_clinical_profile breast_workflow_event", "patient_guidance"),
    PATHOLOGY: ("breast_workflow_event breast_clinical_profile", ""),
    TRIAGE: ("triage_assessment triage_override ai_task encounter", ""),
    FOLLOWUP: ("followup_plan breast_workflow_event", "followup_plan breast_workflow_event"),
    TIMELINE: ("encounter image breast_workflow_event", "encounter image breast_workflow_event"),
    KB_TOOL: ("kb_documents kb_chunks", "kb_chunk"),
}
TOOL_SPECS = tuple(
    ToolSpec(name=name, label=label, roles=_STAFF if name in STAFF_ONLY else _STAFF + ("patient",),
             tables=tuple(_POLICY[name][0].split()), patient_sources=tuple(_POLICY[name][1].split()),
             patient_kb_scopes=("public",) if name == KB_TOOL else ())
    for name, label in {**LABELS, KB_TOOL: "知识库检索"}.items())
TOOL_BY_NAME = {spec.name: spec for spec in TOOL_SPECS}


def preflight(actor, data, *, patient_context):
    if patient_context and actor.role == "patient" and data.intent in STAFF_ONLY:
        fail(403, "AGENT_TOOL_FORBIDDEN", "当前身份无法查看该内部评估")


async def resolve_stage1(conn, actor, data, *, patient_context, snapshot_fn=compute_snapshot):
    preflight(actor, data, patient_context=patient_context)
    if not patient_context:
        return None, None
    if data.query_mode == "combined" and data.patient_id is None:
        fail(422, "AGENT_PATIENT_REQUIRED", "请选择患者")
    person = await resolve(conn, actor, data.patient_id)
    if data.expected_snapshot_id is None:
        fail(422, "AGENT_SNAPSHOT_REQUIRED", "请提供档案快照")
    snapshot = await snapshot_fn(conn, person.id)
    if snapshot != data.expected_snapshot_id:
        fail(409, "AGENT_STALE_SNAPSHOT", "请刷新档案")
    return person, snapshot


def validate_stage1_plan(plan, actor, *, patient_context):
    if (len(set(plan.tools)) != len(plan.tools) or any(n not in TOOL_BY_NAME for n in plan.tools)
            or KB_TOOL in plan.tools and (patient_context or not plan.kb)):
        fail(422, "AGENT_INVALID_PLAN", "工具计划无效")
    if any(actor.role not in TOOL_BY_NAME[n].roles for n in plan.tools):
        fail(403, "AGENT_TOOL_FORBIDDEN", "当前身份无法使用该工具")


def validate_tool_result(name, actor, result):
    spec = TOOL_BY_NAME[name]
    if (result.name != name or any(c.tool != name for c in result.citations)
            or actor.role == "patient" and (
                any(c.source_type not in spec.patient_sources or
                    name == KB_TOOL and c.kb_scope not in spec.patient_kb_scopes for c in result.citations)
                or name == KB_TOOL and any(h.scope != "public" for h in result.facts["hits"]))):
        fail(500, "AGENT_POLICY_VIOLATION", "工具结果不符合访问策略")
    return result


async def execute_tool(name, conn, actor, person, question, *, query_mode="kb", kb_doc_ids=None):
    if name not in TOOL_BY_NAME or actor.role not in TOOL_BY_NAME[name].roles:
        fail(403, "AGENT_TOOL_FORBIDDEN", "当前身份无法使用该工具")
    if name == KB_TOOL:
        result = await KB_TOOLS[name](actor, question, query_mode=query_mode, kb_doc_ids=kb_doc_ids)
    else:
        result = await TOOLS[name](conn, actor, person, question)
    return validate_tool_result(name, actor, result)
