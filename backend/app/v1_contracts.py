"""Contracts for the V1.0 extensions."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, FiniteFloat, SecretStr, model_validator

from .contracts import Code, Comparison, LesionResult, Quality, Strict

class PortalAccountIn(Strict):
    password: Annotated[SecretStr, Field(min_length=12, max_length=256)]

class PortalAccountOut(BaseModel):
    patient_id: UUID
    username: Code

class LesionIn(Strict):
    first_encounter_id: UUID
    anatomical_site: Code

class ObservationIn(Strict):
    annotation_id: UUID

class ObservationOut(ObservationIn):
    lesion_id: UUID
    image_id: UUID
    encounter_id: UUID
    linked_at: datetime

class LesionSummary(LesionIn):
    id: UUID
    patient_id: UUID
    created_at: datetime

class LesionOut(LesionSummary):
    observations: list[ObservationOut]

class ReviewIn(Strict):
    decision: Literal["approved", "corrected", "rejected"]
    notes: Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]
    corrected_result: Quality | LesionResult | Comparison | None = None

    @model_validator(mode="after")
    def correction_matches_decision(self):
        if (self.decision == "corrected") != (self.corrected_result is not None):
            raise ValueError("A corrected result is required only for a corrected decision")
        return self

class ReviewOut(ReviewIn):
    id: UUID
    task_id: UUID
    reviewer_id: UUID
    reviewed_at: datetime

class ReviewHistory(BaseModel):
    status: Literal["pending", "approved", "corrected", "rejected"]
    reviews: list[ReviewOut]

Point = tuple[FiniteFloat, FiniteFloat, FiniteFloat]

class CTGeometry(Strict):
    shape_zyx: tuple[int, int, int]
    spacing_xyz_mm: Point
    origin_lps_mm: Point
    direction_x: Point
    direction_y: Point
    direction_z: Point

class CTOut(BaseModel):
    id: UUID
    encounter_id: UUID
    consent_id: UUID
    geometry: CTGeometry
    created_at: datetime

class MarkerIn(Strict):
    label_code: Code
    space: Literal["voxel_xyz", "lps_mm"]
    position: Point
    lesion_id: UUID | None = None

class MarkerOut(BaseModel):
    id: UUID
    study_id: UUID
    author_id: UUID
    label_code: Code
    voxel_xyz: Point
    lps_mm: Point
    lesion_id: UUID | None
    created_at: datetime
