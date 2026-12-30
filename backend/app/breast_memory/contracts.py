from typing import Literal

from pydantic import Field, model_validator

from ..breast_agent.contracts import ToolName
from ..contracts import Strict
from . import guard

Kind = Literal["experience", "observation", "mental_model"]


class Preferences(Strict):
    tone: Literal["default", "warm", "direct", "teacher"] = "default"
    length: Literal["normal", "short", "full"] = "normal"
    habits: list[Literal["plain", "steps", "evidence", "polite"]] = Field(default_factory=list, max_length=4)


class MemoryInput(Strict):
    @model_validator(mode="before")
    @classmethod
    def reject_clinical_keys(cls, value):
        guard.check_source(value, keys_only=True)
        return value


class Confirmed(MemoryInput):
    confirm_no_phi: bool = Field(False, strict=True)


class ReflectIn(Confirmed):
    bank_id: str


class RetainIn(ReflectIn):
    kind: Literal["experience", "observation"]
    content: str
    tags: list[str] = Field(default_factory=list)
    source: str | dict | None = None


class RecallIn(MemoryInput):
    query: str
    bank_ids: list[str] | None = None
    limit: int = Field(3, ge=1, le=5)


class FeedbackIn(Confirmed):
    signal: Literal["helpful", "needs_review", "wrong_route", "too_technical", "missing_kb"]
    workspace_tab: str | None = Field(None, pattern=r"^[a-z0-9_-]{1,32}$")
    query_mode: Literal["auto", "patient", "kb", "combined"] | None = None
    tools: list[ToolName] = Field(default_factory=list, max_length=5)
    request_id: str | None = Field(None, pattern=r"^[A-Za-z0-9_.:-]{8,100}$")
    note: str | None = None
