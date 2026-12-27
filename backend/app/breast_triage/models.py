"""Pydantic contracts for the breast benign/malignant triage suggestion module.

Boundary: this module emits an auxiliary triage hint only. It never writes
``lesion_nature`` or any clinician-reviewed conclusion to the profile.
"""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from ..contracts import Label, Score, Short, Strict, Version
from ..measurements import MeasurementInput, Percent, measurement

Shape = Literal["oval", "round", "irregular", "unknown"]
Margin = Literal["circumscribed", "microlobulated", "indistinct", "spiculated", "unknown"]
Calcification = Literal[
    "none", "typical_benign", "pleomorphic", "fine_linear_branching", "unknown"
]
Birads = Literal["0", "1", "2", "3", "4A", "4B", "4C", "5", "6"]
ReceptorStatus = Literal["positive", "negative", "unknown"]
Her2Status = Literal["0", "1+", "2+", "3+", "positive", "negative", "equivocal", "unknown"]

Suggestion = Literal["benign", "indeterminate", "suspicious"]


class LesionDescriptors(MeasurementInput):
    """Structured mammogram/imaging descriptors. No raw pixels are accepted here."""

    size_mm: Annotated[float, Field(ge=0, le=200), measurement(200)] | None = None
    shape: Shape | None = None
    margin: Margin | None = None
    calcification: Calcification | None = None
    asymmetry: bool | None = None
    skin_retraction: bool | None = None
    nipple_retraction: bool | None = None
    lymph_node_enlarged: bool | None = None
    birads: Birads | None = None


class ReceptorFeatures(MeasurementInput):
    """Pathology/receptor features when already recorded; optional at pre-screening."""

    er_status: ReceptorStatus | None = None
    pr_status: ReceptorStatus | None = None
    her2_status: Her2Status | None = None
    ki67_percent: Percent | None = None


class BreastTriageIn(MeasurementInput):
    age: Annotated[int, Field(ge=0, le=120, strict=True)] | None = None
    sex: Literal["female", "male", "other", "unknown"] = "unknown"
    risk_factors: dict[Label, bool] = Field(default_factory=dict, max_length=30)
    lesion: LesionDescriptors | None = None
    receptors: ReceptorFeatures | None = None


class RuleHit(Strict):
    rule_id: Label
    label: Short
    rationale: Short
    weight: Score


class ModelMeta(Strict):
    name: Short
    version: Version
    trained_on: Short
    simulated: bool
    feature_count: int
    cohort_note: Annotated[str, Field(max_length=1000)]


class DatasetStatus(Strict):
    source: Literal["public", "synthetic_fallback"]
    cbis_available: bool
    cmmd_available: bool
    cbis_entries: int | None = None
    cmmd_entries: int | None = None
    note: Short


class BreastTriageOut(Strict):
    patient_id: UUID
    suggestion: Suggestion
    benign_prob: Score
    malignant_prob: Score
    rule_hits: list[RuleHit]
    evidence: dict[str, list[str]]
    model: ModelMeta
    dataset: DatasetStatus
    review_required: Literal[True] = True
    simulated: bool
    disclaimer: Short


class ModelInfoOut(Strict):
    model: ModelMeta
    feature_names: list[Label]
    band_thresholds: dict[str, float]
