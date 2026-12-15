"""Read-only comparison of structured breast reports."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field, StrictFloat, StringConstraints

from .breast_routes import Staff
from .contracts import Short, Strict
from .db import engine
from .domain import owned_patient
from .http_guard import JSONInputRoute

router = APIRouter(prefix="/v1", tags=["breast pCR"], route_class=JSONInputRoute)


def _load(name: str):
    # The source directory contains a hyphen and contracts.py clashes with other modules.
    path = Path(__file__).resolve().parents[2] / "ai_models" / "breast-pcr" / "src"
    spec = spec_from_file_location(f"breast_pcr_{name}", path / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare_reports = _load("report_compare").compare_reports
build_compare_block = _load("contracts").build_compare_block
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Percent = Annotated[StrictFloat, Field(ge=0, le=100)] | Annotated[
    str, StringConstraints(max_length=40, pattern=r"^\s*(?:[<>≤≥＜＞≦≧]=?|小于|大于|不超过|至少|至多)?\s*(?:100(?:\.0+)?|[0-9]{1,2}(?:\.[0-9]+)?)\s*%?\s*$")
]
Value = Text | StrictFloat | None


class BaselineFields(Strict):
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


class PostFields(BaselineFields):
    ypT: Short | None = None
    ypN: Short | None = None
    mp_grade: Short | Annotated[StrictFloat, Field(ge=1, le=5)] | None = None
    rcb_grade: Short | None = None
    response_text: Text | None = None


class CompareIn(Strict):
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
