"""Feature assembly and fixed-dimension encoding for breast triage.

The encoder only consumes structured descriptors; pixel extraction belongs to the
lesion-detection module (Camelyon/BCNB line), not to this triage slice.
"""
from __future__ import annotations

from typing import Any

# Risk-factor keys recognised by this module. Unknown keys are kept in the merged
# record for audit but do not enter the fixed feature vector.
KNOWN_RISK_FACTORS = frozenset({
    "family_history_breast_cancer",
    "prior_benign_biopsy",
    "hormone_therapy",
    "palpable_mobile_lump",
    "skin_dimpling_or_retraction",
    "axillary_lymph_node_enlarged",
})

FEATURE_NAMES = [
    "age_norm",
    "family_history_breast_cancer",
    "prior_benign_biopsy",
    "hormone_therapy",
    "palpable_mobile_lump",
    "skin_dimpling_or_retraction",
    "axillary_lymph_node_enlarged",
    "shape_irregular",
    "margin_spiculated",
    "margin_indistinct",
    "calcification_pleomorphic",
    "calcification_fine_linear_branching",
    "asymmetry",
    "birads_high",
    "her2_positive",
    "ki67_high",
]

# The legacy birads_high bit pools category 6 with 4B/4C/5.
POST_DIAGNOSIS_FEATURE_NAMES = ("birads_high", "her2_positive", "ki67_high")
PRE_DIAGNOSIS_FEATURE_NAMES = tuple(
    name for name in FEATURE_NAMES if name not in POST_DIAGNOSIS_FEATURE_NAMES
)


def extract_pre_diagnosis(record: dict[str, Any]) -> list[float]:
    """Return only the pre-diagnosis columns in legacy order."""
    vector, _ = encode({**record, "receptors": {}})
    return [v for name, v in zip(FEATURE_NAMES, vector) if name in PRE_DIAGNOSIS_FEATURE_NAMES]


BIRADS_HIGH = {"4B", "4C", "5", "6"}
HER2_POSITIVE = {"3+", "positive"}


def _bool(value: Any) -> bool:
    return value is True


def build_record(person: Any, data: Any) -> dict[str, Any]:
    """Merge the stored patient record with the request descriptors.

    Request risk factors override stored ones; stored descriptors remain the
    fallback when the request omits a field.
    """
    stored_rf = dict(person.risk_factors or {})
    stored_rf.update(data.risk_factors or {})
    lesion = data.lesion.model_dump(exclude_none=True) if data.lesion else {}
    receptors = data.receptors.model_dump(exclude_none=True) if data.receptors else {}
    return {
        "age": data.age if data.age is not None else person.age,
        "sex": data.sex,
        "risk_factors": stored_rf,
        "lesion": lesion,
        "receptors": receptors,
    }


def _evidence(record: dict[str, Any]) -> dict[str, list[str]]:
    provided: list[str] = []
    missing: list[str] = []
    if record["age"] is not None:
        provided.append("age")
    else:
        missing.append("age")
    if record["risk_factors"]:
        provided.append("risk_factors")
    else:
        missing.append("risk_factors")
    if record["lesion"]:
        provided.append("lesion")
    else:
        missing.append("lesion")
    if record["receptors"]:
        provided.append("receptors")
    else:
        missing.append("receptors")
    return {"provided": sorted(provided), "missing": sorted(missing)}


def encode(record: dict[str, Any]) -> tuple[list[float], dict[str, list[str]]]:
    rf = record["risk_factors"]
    lesion = record["lesion"]
    receptors = record["receptors"]

    age = record["age"]
    ki67 = receptors.get("ki67_percent")
    # Offline cohorts bypass the API model. Validate before transforms can
    # silently turn NaN, infinity or a boolean into a plausible feature.
    for field, value, upper in (("age", age, 120), ("ki67_percent", ki67, 100)):
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= upper):
            raise ValueError(f"{field} must be a number in [0, {upper}] or null")
    age_norm = 0.0
    if age is not None:
        age_norm = max(-1.0, min(1.0, (age - 30) / 50))

    skin_retraction = (
        _bool(rf.get("skin_dimpling_or_retraction"))
        or _bool(lesion.get("skin_retraction"))
        or _bool(lesion.get("nipple_retraction"))
    )
    lymph_node = (
        _bool(rf.get("axillary_lymph_node_enlarged"))
        or _bool(lesion.get("lymph_node_enlarged"))
    )
    birads = lesion.get("birads")
    her2 = receptors.get("her2_status")

    vector = [
        age_norm,
        _bool(rf.get("family_history_breast_cancer")),
        _bool(rf.get("prior_benign_biopsy")),
        _bool(rf.get("hormone_therapy")),
        _bool(rf.get("palpable_mobile_lump")),
        skin_retraction,
        lymph_node,
        lesion.get("shape") == "irregular",
        lesion.get("margin") == "spiculated",
        lesion.get("margin") == "indistinct",
        lesion.get("calcification") == "pleomorphic",
        lesion.get("calcification") == "fine_linear_branching",
        _bool(lesion.get("asymmetry")),
        birads in BIRADS_HIGH,
        her2 in HER2_POSITIVE,
        ki67 is not None and ki67 > 20,
    ]
    return [float(value) for value in vector], _evidence(record)
