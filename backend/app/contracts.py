from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator

Code = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
Version = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,80}$")]
Short = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Label = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,64}$")]
Score = Annotated[float, Field(ge=0, le=1)]
Risk = Literal["low","medium","high"]
Level = Literal["routine","priority","urgent"]
TaskType = Literal["quality_check","lesion_detection","longitudinal_compare","triage_support"]
Kind = Literal["post_treatment","surveillance","recall"]
ErrorCode = Literal[
    "UNAUTHENTICATED","INVALID_CREDENTIALS","FORBIDDEN","REAL_IMAGE_DISABLED","IMAGE_NOT_APPROVED",
    "NOT_FOUND","QUALITY_NOT_PASSED","CONSENT_REQUIRED","ANATOMICAL_SITE_REQUIRED",
    "IMAGES_NOT_COMPARABLE","DETECTION_REQUIRED","TRIAGE_INPUT_REQUIRED","VERSION_EXISTS",
    "RESPONSE_EXISTS","IDEMPOTENCY_CONFLICT","TASK_TERMINAL","IMAGE_TOO_LARGE",
    "INVALID_MEDIA_TYPE","INVALID_IMAGE","VALIDATION_ERROR","INVALID_ANSWERS","DUPLICATE_LINK_ID",
    "INVALID_RULESET","RATE_LIMITED","INTERNAL_ERROR","NOT_READY","TASK_TIMEOUT","LEASE_EXPIRED",
    "INFERENCE_FAILED","TRIAGE_OVERRIDE_EXISTS",
    "PORTAL_ACCOUNT_EXISTS","LESION_MISMATCH","OBSERVATION_EXISTS",
    "TASK_NOT_REVIEWABLE","REVIEW_RESULT_MISMATCH","CT_NOT_APPROVED","INVALID_DICOM","CT_OUT_OF_BOUNDS",
    "BODY_TOO_LARGE","BODY_TIMEOUT","TASK_QUEUE_FULL",
]

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ErrorInfo(BaseModel):
    code: ErrorCode
    message: str

class Error(BaseModel):
    detail: ErrorInfo

class Login(Strict):
    username: Code
    password: Annotated[SecretStr, Field(min_length=1,max_length=256)]

class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"

class PatientIn(Strict):
    age: Annotated[int, Field(ge=0,le=120,strict=True)]
    sex: Literal["female","male","other","unknown"]
    risk_factors: dict[Label, bool] = Field(default_factory=dict, max_length=30)
    is_simulated: Literal[True] = True

class PatientOut(PatientIn):
    id: UUID
    created_at: datetime

class ConsentIn(Strict):
    evidence_ref: UUID

class ConsentOut(ConsentIn):
    id: UUID
    patient_id: UUID
    granted_at: datetime
    revoked_at: datetime | None

class VisitIn(Strict):
    patient_id: UUID
    location_code: Code | None = None

class VisitOut(VisitIn):
    id: UUID
    screener_id: UUID
    captured_at: datetime
    status: Literal["registered","assessed"]

class Item(Strict):
    linkId: Label
    type: Literal["boolean","number","single","multiple","text"]
    options: list[Label] = Field(default_factory=list, max_length=30)
    required: bool = True

    @model_validator(mode="after")
    def valid_options(self):
        if (self.type in {"single","multiple"}) != bool(self.options) or len(set(self.options)) != len(self.options):
            raise ValueError("Choice items must have distinct options; others cannot have options")
        return self

class TemplateIn(Strict):
    version: Version
    name: Short
    items: list[Item] = Field(min_length=1,max_length=50)

class TemplateOut(TemplateIn):
    created_at: datetime

Answer = bool | int | float | str | list[Label]

class ResponseIn(Strict):
    template_version: Version
    answers: dict[Label, Answer] = Field(max_length=50)

class ResponseOut(ResponseIn):
    id: UUID
    encounter_id: UUID
    author_id: UUID
    created_at: datetime

class Quality(Strict):
    sharpness: Score
    exposure: Score
    exposure_issue: Literal["none","underexposed","overexposed"]
    occlusion: Score
    composition: Score
    passed: bool
    simulated: bool

class LesionResult(Strict):
    risk: Risk
    findings: list[dict]
    simulated: bool

class Change(Strict):
    area_change_percent: float | None
    morphology_tags: list[str]

class Comparison(Strict):
    baseline_image_id: UUID
    followup_image_id: UUID
    registration_quality: Score
    change_summary: Change
    clinical_note: str
    simulated: bool

class TriageResult(Strict):
    level: Level
    rule_version: Version
    matched_rule: str
    assessment_id: UUID
    followup_id: UUID
    simulated: bool

class ImageOut(BaseModel):
    id: UUID
    encounter_id: UUID
    capture_time: datetime
    anatomical_site: Code | None
    source: Literal["synthetic","public"]
    consent_id: UUID | None
    media_type: Literal["image/png","image/jpeg"]
    quality_status: Literal["pending","passed","rejected"]
    quality_detail: Quality | None

class UploadOut(BaseModel):
    image_id: UUID
    task_id: UUID
    status: Literal["pending"]

class AnnotationIn(Strict):
    coordinates: Annotated[list[tuple[Score,Score]], Field(min_length=3,max_length=50)]
    kind: Literal["suspicious","benign","uncertain"]

class AnnotationOut(AnnotationIn):
    id: UUID
    image_id: UUID
    annotator_id: UUID
    created_at: datetime

class DetectIn(Strict):
    image_id: UUID

class CompareIn(Strict):
    baseline_image_id: UUID
    followup_image_id: UUID
    lesion_id: UUID | None = None

class TriageIn(Strict):
    encounter_id: UUID
    detection_task_id: UUID
    response_id: UUID
    rule_version: Version
    symptoms: list[Label] = Field(default_factory=list, max_length=20)
    followup_type: Kind | None = None

class Rule(Strict):
    name: Version
    when: dict | None
    level: Level

class RulesetIn(Strict):
    version: Version
    rules: list[Rule] = Field(min_length=1,max_length=30)

class RulesetOut(RulesetIn):
    created_at: datetime

class TaskOut(BaseModel):
    task_id: UUID
    task_type: TaskType
    status: Literal["pending","running","succeeded","failed","cancelled"]
    retry_count: int
    result: Quality | LesionResult | Comparison | TriageResult | None
    error_code: ErrorCode | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

class TriageOverrideIn(Strict):
    level: Level
    reason_code: Code

class TriageOverrideOut(TriageOverrideIn):
    id: UUID
    assessment_id: UUID
    reviewer_id: UUID
    reviewed_at: datetime

class AssessmentOut(BaseModel):
    id: UUID
    encounter_id: UUID
    task_id: UUID
    input_summary: dict
    level: Level
    rule_version: Version
    matched_rule: str
    assessed_at: datetime
    override: TriageOverrideOut | None
    effective_level: Level

class FollowupOut(BaseModel):
    id: UUID
    patient_id: UUID
    source_encounter_id: UUID | None
    assessment_id: UUID | None
    followup_type: Kind
    scheduled_at: datetime
    completed_at: datetime | None
    status: Literal["planned","completed"]
    summary: str

class TimelineVisit(VisitOut):
    images: list[ImageOut]
    responses: list[ResponseOut]
    assessments: list[AssessmentOut]

class Timeline(BaseModel):
    patient: PatientOut
    encounters: list[TimelineVisit]
    followups: list[FollowupOut]

class AuditOut(BaseModel):
    id: UUID
    actor_id: str
    action: str
    target_type: str
    target_id: UUID
    timestamp: datetime
    detail: dict
