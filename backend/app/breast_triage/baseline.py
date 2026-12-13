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

ARTIFACT_PATH = Path(__file__).parent / "artifacts" / "baseline_v1.json"


@lru_cache(maxsize=1)
def load_artifact() -> dict:
    data = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
    if len(data["weights"]) != len(data["feature_names"]):
        raise RuntimeError("Baseline artifact dimension mismatch")
    return data


def predict(x: list[float]) -> tuple[float, float]:
    """Return ``(benign_prob, malignant_prob)``; probabilities sum to 1."""
    artifact = load_artifact()
    score = artifact["bias"] + float(np.dot(np.asarray(artifact["weights"]), np.asarray(x)))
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
