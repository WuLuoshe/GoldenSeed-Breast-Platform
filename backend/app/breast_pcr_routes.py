"""Read-only comparison of structured breast reports."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field, StrictFloat, StringConstraints, field_serializer, field_validator

from .breast_pcr_core.contracts import build_compare_block
from .breast_pcr_core.report_compare import compare_reports
from .breast_routes import Staff
from .contracts import Strict
from .db import engine
from .domain import owned_patient
from .http_guard import JSONInputRoute
from .measurements import MeasurementInput, measurement

router = APIRouter(prefix="/v1", tags=["breast pCR"], route_class=JSONInputRoute)

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Percent = Annotated[StrictFloat, Field(ge=0, le=100), measurement(100)] | Annotated[
    str, StringConstraints(max_length=40, pattern=r"^\s*(?:[<>≤≥＜＞≦≧]=?|小于等于|大于等于|不超过|不大于|不少于|不小于|不高于|不低于|小于|低于|大于|高于|超过|最多|最少|至少|至多|约)?\s*(?:100(?:\.0+)?|[0-9]{1,2}(?:\.[0-9]+)?)\s*%?\s*$")
]
Value = Text | StrictFloat | None


class BaselineFields(MeasurementInput):
    er_status: Short | None = None
    er_percent: Percent | None = None
    pr_status: Short | None = None
    pr_percent: Percent | None = None
    her2_status: Short | None = None
    ki67_percent: Percent | None = None
    molecular_subtype: Short | None = None
    ct_stage: Short | None = None
    cn_stage: Short | None = None
    grade: Short | Annotated[StrictFloat, Field(ge=1, le=3)] | None = None
    neoadjuvant_regimen: Text | None = None

    @field_validator("grade", mode="before")
    @classmethod
    def discrete_grade(cls, value):
        # Preserve the numeric wire contract but compare only discrete integer grades.
        if isinstance(value, float):
            raise ValueError("Numeric grade must be an integer")
        return value

    @field_serializer("grade")
    def serialize_grade(self, value):
        return int(value) if isinstance(value, float) else value


class PostFields(BaselineFields):
    ypT: Short | None = None
    ypN: Short | None = None
    mp_grade: Short | Annotated[StrictFloat, Field(ge=1, le=5), measurement(5, 1)] | None = None
    rcb_grade: Short | None = None
    response_text: Text | None = None


class CompareIn(MeasurementInput):
    baseline: BaselineFields
    post: PostFields


class PostRow(Strict):
    field: Short
    label: Short
    post: Value


class CompareRow(PostRow):
    baseline: Value
    change: Short
    note: Annotated[str, Field(max_length=1100)]


class CompareOut(Strict):
    patient_id: UUID
    rows: list[CompareRow]
    post_only: list[PostRow]
    disclaimer: Text


class PcrStatus(Strict):
    compare_ready: Literal[True] = True
    tabular_baseline: str = "仅通过合成数据和单元测试验证"
    real_data: str = "117+333 例真实数据待授权，训练与独立外测待完成"
    metrics: None = None


@router.get("/breast-pcr/status", response_model=PcrStatus)
async def pcr_status(actor: Staff):
    return PcrStatus()


@router.post("/patients/{pid}/pcr-compare", response_model=CompareOut)
async def pcr_compare(pid: UUID, data: CompareIn, actor: Staff):
    async with engine.connect() as conn:
        await owned_patient(conn, actor, str(pid))
    result = compare_reports(data.baseline.model_dump(), data.post.model_dump(), str(pid))
    return build_compare_block(result)
