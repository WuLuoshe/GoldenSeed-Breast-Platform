"""HTTP routes for the breast benign/malignant triage auxiliary hint.

Access: screener/clinician/admin can run a suggestion. The endpoint never writes
``lesion_nature``; that conclusion stays clinician-only via ``breast_routes``.
"""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from ..auth import Actor, roles
from ..db import engine
from ..domain import owned_patient, record as audit_record
from ..http_guard import JSONInputRoute
from . import baseline, datasets, features, rules
from .models import BreastTriageIn, BreastTriageOut, DatasetStatus, ModelInfoOut, RuleHit

router = APIRouter(prefix="/v1", tags=["breast triage"], route_class=JSONInputRoute)
Staff = Annotated[Actor, Depends(roles("screener", "clinician", "admin"))]

DISCLAIMER = "本结果为 AI 辅助分流提示，不构成诊断；良恶性结论与管理路径须由医生复核后落库。"
BAND_THRESHOLDS = {"suspicious_probability": 0.65, "benign_probability": 0.35}


def _assemble(patient_id: str, record: dict) -> BreastTriageOut:
    vector, evidence = features.encode(record)
    benign_prob, malignant_prob = baseline.predict(vector)
    hits = rules.evaluate(record)
    suggestion = rules.decide(malignant_prob, hits)
    dataset = DatasetStatus(**datasets.cohort_status())
    meta = baseline.model_meta()
    simulated = bool(meta["simulated"]) or dataset.source == "synthetic_fallback"
    return BreastTriageOut(
        patient_id=patient_id,
        suggestion=suggestion,
        benign_prob=benign_prob,
        malignant_prob=malignant_prob,
        rule_hits=[
            RuleHit(
                rule_id=hit["rule_id"],
                label=hit["label"],
                rationale=hit["rationale"],
                weight=hit["weight"],
            )
            for hit in hits
        ],
        evidence=evidence,
        model=meta,
        dataset=dataset,
        simulated=simulated,
        disclaimer=DISCLAIMER,
    )


@router.post("/patients/{pid}/breast-triage", response_model=BreastTriageOut)
async def create_triage_suggestion(pid: UUID, data: BreastTriageIn, actor: Staff):
    async with engine.begin() as conn:
        person = await owned_patient(conn, actor, str(pid))
        record = features.build_record(person, data)
        result = _assemble(str(pid), record)
        await audit_record(
            conn,
            actor,
            "breast_triage_suggestion",
            "patient",
            str(pid),
            suggestion=result.suggestion,
            benign_prob=result.benign_prob,
            malignant_prob=result.malignant_prob,
            simulated=result.simulated,
            rule_ids=[hit.rule_id for hit in result.rule_hits],
            dataset_source=result.dataset.source,
        )
    return result


@router.get("/breast-triage/model-info", response_model=ModelInfoOut)
async def model_info(actor: Staff):
    artifact = baseline.load_artifact()
    return ModelInfoOut(
        model=baseline.model_meta(),
        feature_names=artifact["feature_names"],
        band_thresholds=BAND_THRESHOLDS,
    )


@router.get("/breast-triage/dataset-status", response_model=DatasetStatus)
async def dataset_status(actor: Staff):
    return DatasetStatus(**datasets.cohort_status())
