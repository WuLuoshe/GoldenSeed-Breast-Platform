from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import field_validator, model_serializer, Field, StringConstraints

from ..contracts import Strict

Role = Literal["screener", "clinician", "admin", "patient"]
RefusalCode = Literal["DIAGNOSIS_REQUEST", "TREATMENT_OR_PRESCRIPTION_REQUEST", "WRITE_REQUEST", "EMERGENCY_RED_FLAG", "UNGROUNDED_REQUEST", "PROMPT_INJECTION", "OUT_OF_SCOPE", "KB_NO_RESULTS"]
ToolName = Literal[
    "get_patient_overview", "get_clinical_profile", "get_pathology_review",
    "get_triage_status", "get_followup_status", "get_care_timeline", "search_knowledge_base",
]
Intent = Literal["auto", "get_patient_overview", "get_clinical_profile",
                 "get_pathology_review", "get_triage_status",
                 "get_followup_status", "get_care_timeline"]

class AgentQueryIn(Strict):
    kb_doc_ids: list[UUID] | None = Field(default=None, max_length=20)
    request_id: Annotated[str, Field(min_length=8, max_length=100,
                                     pattern=r"^[A-Za-z0-9_.:-]+$")]
    patient_id: UUID | None = None           # patient: defaults to self; staff: required
    question: Annotated[str, StringConstraints(strip_whitespace=True,
                                               min_length=1, max_length=1000)]
    expected_snapshot_id: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    query_mode: Literal["auto", "patient", "kb", "combined"] = "auto"
    intent: Intent = "auto"
    workspace_tab: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32,
                                                     pattern=r"^[a-z0-9_-]+$")] | None = None

    @field_validator("workspace_tab", mode="before")
    @classmethod
    def _empty_tab_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

class AgentToolInfo(Strict):
    name: ToolName
    label: str
    roles: list[Role]  # "screener" | "clinician" | "admin" | "patient"

class AgentStatusOut(Strict):
    kb_enabled: bool = False
    kb_doc_count: int | None = None
    kb_llm_enabled: bool = False
    enabled: bool = True
    mode: Literal["deterministic", "llm_enhanced"]
    llm_configured: bool
    disclaimer: str
    tools: list[AgentToolInfo]
    patient_id: UUID | None = None
    snapshot_id: str | None = None          # 64 lowercase hex
    review_status: Literal["pending_review", "clinician_signed"] | None = None
    is_initialized: bool | None = None

SourceType = Literal[
    "patient", "breast_clinical_profile", "breast_workflow_event", "followup_plan",
    "triage_assessment", "triage_override", "encounter", "image", "ai_task",
    "derived_conflict", "patient_guidance", "kb_chunk",
]

class AgentCitation(Strict):
    id: str                                  # "c1", "c2", ...
    tool: ToolName
    source_type: SourceType
    source_id: str                           # row UUID / event UUID / patient id for derived
    fields: list[str] = Field(min_length=1, max_length=8)
    label: str                               # human label, role-safe
    excerpt: Annotated[str, Field(max_length=500)] | None = None
    locator: Annotated[str, Field(max_length=120)] | None = None
    source_url: Annotated[str, Field(max_length=2048)] | None = None
    kb_scope: Literal["public", "clinical_staff"] | None = None
    doc_id: str | None = None
    observed_at: datetime | None = None

    @model_serializer(mode="wrap")
    def serialize(self, handler):
        result = handler(self)
        if self.source_type != "kb_chunk":
            for key in ("excerpt", "locator", "source_url", "kb_scope", "doc_id"):
                result.pop(key, None)
        return result


class AgentNavigation(Strict):
    tab: Literal["profile", "reports", "screening", "followup",
                 "timeline", "viewer", "appointments"]
    label: str
    reason: str | None = None

class AgentSection(Strict):
    title: str
    body: str
    citation_ids: list[str] = Field(default_factory=list)

class AgentGuardrail(Strict):
    decision: Literal["pass", "refuse"]
    code: RefusalCode | None = None
    redactions: list[str] = Field(default_factory=list)
    manual_review_required: bool = False

Confidence = Literal["high", "medium", "low"]


class ReasoningStep(Strict):
    step: Literal["analyze_query", "plan_evidence", "execute_and_crosscheck", "synthesize", "self_verify"]
    status: Literal["done", "skipped", "fallback"]
    summary: Annotated[str, Field(min_length=1, max_length=160)]


class AgentResponse(Strict):
    suggested_prompts: list[str] | None = None
    confidence: Confidence | None = None
    confidence_reason: Annotated[str, Field(max_length=120)] | None = None
    reasoning_trace: list[ReasoningStep] | None = None
    router_source: Literal["legacy", "hybrid"] | None = None
    request_id: str
    patient_id: UUID | None = None
    snapshot_id: str | None = None
    mode: Literal["single_tool", "multi_tool", "refusal", "kb"]
    tools: list[ToolName]
    source: Literal["deterministic", "llm"]
    fallback_reason: str | None = None
    answer: str
    sections: list[AgentSection]
    citations: list[AgentCitation]
    navigation: list[AgentNavigation]
    guardrail: AgentGuardrail
    disclaimer: str
    generated_at: datetime
