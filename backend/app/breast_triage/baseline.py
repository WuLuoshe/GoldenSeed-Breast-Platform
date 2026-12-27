"""Deterministic logistic baseline over the fixed feature vector.

The shipped artifact is a calibrated demo baseline (``simulated=true``). When the
public CBIS-DDSM/CMMD cohort lands locally, retrain with
``scripts/breast_triage_baseline`` and replace the artifact; the request path does
not change.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .features import FEATURE_NAMES

ARTIFACT_PATH = Path(__file__).parent / "artifacts" / "baseline_v1.json"


@lru_cache(maxsize=1)
def load_artifact() -> dict:
    data = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
    if data.get("feature_names") != list(FEATURE_NAMES):
        raise ValueError("Baseline artifact feature_names mismatch or incorrect order")
    weights = np.asarray(data["weights"], dtype=float)
    bias = np.asarray(data["bias"], dtype=float)
    if weights.shape != (len(FEATURE_NAMES),) or bias.ndim != 0:
        raise ValueError("Baseline artifact dimension mismatch")
    if not np.isfinite(weights).all() or not np.isfinite(bias):
        raise ValueError("Baseline weights and bias must be finite")
    data.update(weights=weights.tolist(), bias=float(bias))
    return data


def predict(x: list[float]) -> tuple[float, float]:
    """Return ``(benign_prob, malignant_prob)``; probabilities sum to 1."""
    artifact = load_artifact()
    vector = np.asarray(x, dtype=float)
    if vector.shape != (len(FEATURE_NAMES),) or not np.isfinite(vector).all():
        raise ValueError("Expected a finite baseline feature vector of the configured length")
    score = artifact["bias"] + float(np.dot(artifact["weights"], vector))
    if not np.isfinite(score):
        raise ValueError("Baseline score must be finite")
    malignant = 1.0 / (1.0 + float(np.exp(-score)))
    malignant = min(1.0, max(0.0, malignant))
    return 1.0 - malignant, malignant


def model_meta() -> dict:
    artifact = load_artifact()
    return {
        "name": artifact["model_name"],
        "version": artifact["version"],
        "trained_on": artifact["trained_on"],
        "simulated": artifact["simulated"],
        "feature_count": len(artifact["feature_names"]),
        "cohort_note": artifact["cohort_note"],
    }
