"""Regression tests for Fix-3: algorithms, ML pipelines & FROC evaluation.

Covers H7, H8, M18, H9, H10, H11, H12, H13, M17 and L3.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from app.breast_triage.cohort_convert import convert_rows, row_to_record
from scripts import breast_triage_baseline as baseline
from scripts.breast_triage_baseline import (
    group_keys,
    high_sensitivity_threshold,
    metrics_at,
    rank_auc,
    youden_threshold,
)

ROOT = Path(__file__).resolve().parents[2]


def _load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


LABELS = _load_module("breast_pcr_labels_bugfix", "ai_models/breast-pcr/src/labels.py")
FROC = _load_module("genbio_eval_froc_ab_bugfix", "ai_models/genbio-he/scripts/eval_froc_ab.py")


# ------------------------------------------------------------------ H7: rank_auc ties
def test_h7_rank_auc_ties_use_average_ranks() -> None:
    assert rank_auc(np.array([0.5, 0.5]), np.array([0.0, 1.0])) == pytest.approx(0.5)
    assert rank_auc(np.array([0.5, 0.5]), np.array([1.0, 0.0])) == pytest.approx(0.5)
    # pos ranks: 0.9 -> 4, tied 0.3 -> average rank 2; (4 + 2 - 3) / 4 = 0.75
    assert rank_auc(np.array([0.3, 0.3, 0.3, 0.9]), np.array([1.0, 0.0, 0.0, 1.0])) == pytest.approx(0.75)


# ------------------------------------------------- H8: thresholds without premature rounding
def test_h8_youden_uses_raw_scores_without_rounding() -> None:
    prob = np.array([0.2, 0.80006])
    y = np.array([0.0, 1.0])
    threshold, j = youden_threshold(prob, y)
    assert threshold == pytest.approx(0.80006, abs=1e-12)
    assert j == pytest.approx(1.0)
    stats = metrics_at(prob, y, threshold)
    assert stats["sensitivity"] == 1.0
    assert stats["specificity"] == 1.0
    assert stats["threshold"] == pytest.approx(0.80006, abs=1e-12)


def test_h8_high_sensitivity_uses_raw_scores_without_rounding() -> None:
    prob = np.array([0.2, 0.80006])
    y = np.array([0.0, 1.0])
    threshold = high_sensitivity_threshold(prob, y, target=0.95)
    assert threshold is not None
    assert threshold == pytest.approx(0.80006, abs=1e-12)
    stats = metrics_at(prob, y, threshold)
    assert stats["sensitivity"] == 1.0
    assert stats["specificity"] == 1.0


def _write_cohort(path: Path, patients: int = 12, prefix: str = "P") -> None:
    lines = []
    for index in range(patients):
        malignant = index % 2 == 0
        lines.append(json.dumps({
            "patient_id": f"{prefix}{index}",
            "age": 40 + index,
            "sex": "unknown",
            "risk_factors": {},
            "lesion": ({"shape": "irregular", "margin": "spiculated", "birads": "5"}
                       if malignant else {"shape": "oval", "margin": "circumscribed", "birads": "3"}),
            "receptors": {},
            "label": "malignant" if malignant else "benign",
        }, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _run_baseline(tmp_path: Path, monkeypatch, *, source_type: str = "public_cohort",
                  oof_fn=None, external: bool = False) -> dict:
    cohort = tmp_path / "cohort.jsonl"
    artifact = tmp_path / "artifact.json"
    manifest = tmp_path / "manifest.json"
    _write_cohort(cohort, patients=12)
    info = {
        "source_type": source_type,
        "dataset_name": "fixture",
        "license_or_approval": "fixture",
        "label_source": "fixture",
        "sha256": hashlib.sha256(cohort.read_bytes()).hexdigest(),
    }
    manifest.write_text(json.dumps(info), encoding="utf-8")

    def _fit(X, y):
        return np.zeros(X.shape[1]), 0.0, 0.0, 1

    def _cross_validate(X, y, *args, **kwargs):
        probs = oof_fn(y) if oof_fn is not None else 0.2 + 0.6 * y
        return probs, [], {}

    monkeypatch.setattr(baseline, "fit", _fit)
    monkeypatch.setattr(baseline, "cross_validate", _cross_validate)
    argv = [
        "breast_triage_baseline",
        "--cohort", str(cohort),
        "--provenance-manifest", str(manifest),
        "--folds", "2",
        "--artifact", str(artifact),
    ]
    if external:
        ext = tmp_path / "external.jsonl"
        _write_cohort(ext, patients=12, prefix="EXT")
        argv.extend(["--external", str(ext)])
    monkeypatch.setattr(sys, "argv", argv)
    baseline.main()
    return json.loads(artifact.read_text(encoding="utf-8"))


def test_h8_frozen_thresholds_keep_full_precision(tmp_path: Path, monkeypatch) -> None:
    payload = _run_baseline(
        tmp_path, monkeypatch, external=True,
        oof_fn=lambda y: np.where(y == 1, 0.80006, 0.2),
    )
    frozen = payload["external_validation"]["frozen_thresholds"]
    assert frozen["youden"] == pytest.approx(0.80006, abs=1e-12)
    assert frozen["youden"] != pytest.approx(0.8001, abs=1e-12)
    assert frozen["high_sensitivity"] == pytest.approx(0.80006, abs=1e-12)
    assert payload["holdout_metrics"]["at_youden"]["threshold"] == pytest.approx(0.80006, abs=1e-12)
    ext_metrics = payload["external_validation"]["metrics"]
    assert ext_metrics["at_youden"]["threshold"] == pytest.approx(0.80006, abs=1e-12)


# ------------------------------------------------------------ M18: trained_on prefix
@pytest.mark.parametrize("source_type,expected_prefix", [
    ("public_cohort", "public-cohort"),
    ("authorized_hospital", "authorized-hospital"),
])
def test_m18_trained_on_uses_actual_source_type(tmp_path: Path, monkeypatch,
                                                source_type: str, expected_prefix: str) -> None:
    payload = _run_baseline(tmp_path, monkeypatch, source_type=source_type)
    assert payload["simulated"] is False
    assert payload["trained_on"] == f"{expected_prefix}:fixture"


# ------------------------------------------------ H9: image_id is not a patient_id
def test_h9_image_id_is_stored_separately_from_patient_id() -> None:
    record, _ = row_to_record({"image_id": "IMG1", "pathology": "MALIGNANT"})
    assert record["image_id"] == "IMG1"
    assert record["patient_id"] is None


def test_h9_image_only_rows_remain_ungrouped() -> None:
    rows = [
        {"image_id": "IMG1", "pathology": "MALIGNANT"},
        {"image_id": "IMG2", "pathology": "BENIGN"},
    ]
    records, stats = convert_rows(rows)
    assert stats["kept"] == 2
    assert [r["patient_id"] for r in records] == [None, None]
    assert [r["image_id"] for r in records] == ["IMG1", "IMG2"]
    keys, ungrouped = group_keys(records)
    assert ungrouped == 2
    assert len(set(keys)) == 2


def test_h9_patient_id_and_image_id_are_kept_separately() -> None:
    record, _ = row_to_record({"patient_id": "P1", "image_id": "IMG9", "pathology": "BENIGN"})
    assert record["patient_id"] == "P1"
    assert record["image_id"] == "IMG9"


# ------------------------------------------------- H10: strict ypT staging tokens
@pytest.mark.parametrize("ypt", [
    "ypT1 (10mm)", "ypT1a", "1b", "ypT1c", "ypT1mi", "ypT2", "ypT3", "ypT4b", "T2 (25mm)",
])
def test_h10_residual_invasive_t_stage_is_non_pcr(ypt: str) -> None:
    label, reason = LABELS.resolve_label({"ypT": ypt, "ypN": "ypN0"})
    assert label == 0, reason


@pytest.mark.parametrize("ypt", ["ypT0", "ypTis", "T0", "Tis", "ypT0is", "ypT0/is"])
def test_h10_t0_or_in_situ_with_ypn0_is_pcr(ypt: str) -> None:
    label, reason = LABELS.resolve_label({"ypT": ypt, "ypN": "ypN0"})
    assert label == 1, reason


def test_h10_ypn0_alone_is_not_treated_as_t0() -> None:
    assert LABELS.resolve_label({"ypN": "ypN0"})[0] is None
    assert LABELS.resolve_label({"ypT": "ypN0", "ypN": "ypN0"})[0] is None


# ------------------------------------- H11: missing / boolean normalization before exclusion
def test_h11_missing_pcr_response_does_not_hide_pending_status() -> None:
    assert LABELS.resolve_label(
        {"pcr_response": float("nan"), "status": "pending", "label": "pcr"}
    )[0] is None
    assert LABELS.resolve_label(
        {"pcr_response": "NaN", "status": "pending", "label": "pcr"}
    )[0] is None
    assert LABELS.resolve_label(
        {"pcr_response": "", "status": "pending", "label": "pcr"}
    )[0] is None
    assert LABELS.resolve_label(
        {"pcr_response": None, "status": "pending", "label": "pcr"}
    )[0] is None


@pytest.mark.parametrize("flag_key,value", [
    ("surgery_done", 0), ("surgery_done", "0"), ("surgery_done", False),
    ("surgery_done", "false"), ("surgery_done", "no"),
    ("neoadjuvant_done", 0), ("neoadjuvant_done", "no"),
])
def test_h11_false_like_flags_exclude_record(flag_key: str, value) -> None:
    label, reason = LABELS.resolve_label({flag_key: value, "label": "pcr"})
    assert label is None, reason


@pytest.mark.parametrize("value", [1, "1", True, "true", "yes"])
def test_h11_true_like_flags_do_not_exclude_record(value) -> None:
    label, reason = LABELS.resolve_label({"surgery_done": value, "label": "pcr"})
    assert label == 1, reason


def test_h11_missing_flags_are_not_treated_as_false() -> None:
    assert LABELS.resolve_label({"surgery_done": None, "label": "pcr"})[0] == 1
    assert LABELS.resolve_label({"surgery_done": float("nan"), "label": "pcr"})[0] == 1


# -------------------------------------------------------- FROC (in-memory mock slides)
def _slide(slide_id: str, rows, lesion_area=None, cover=None) -> dict:
    return {
        "slide": slide_id,
        "label": 1,
        "rows": rows,
        "lesion_area": lesion_area or {},
        "cover": cover or {},
        "blocks": len(rows),
    }


def test_h12_small_lesion_buckets_count_detected_lesions() -> None:
    slides = [_slide("S1", [(5.0, 1)], lesion_area={1: 2.0}, cover={1: 3})]
    result = FROC.evaluate_slides(slides, budgets=[1])
    op = result["operating_point_1fp"]
    assert op["lesions_detected"] == 1
    assert op["lesion_sens"] == 1.0
    bucket = result["small_lesion"]["0.5-5mm2"]
    assert bucket["lesions"] == 1
    assert bucket["detected"] == 1
    assert bucket["covered_missed"] == 0
    assert bucket["no_cover"] == 0


def test_h12_covered_but_undetected_lesion_is_missed_not_detected() -> None:
    slides = [_slide("S1", [(5.0, 1)],
                     lesion_area={1: 2.0, 2: 2.0}, cover={1: 3, 2: 3})]
    result = FROC.evaluate_slides(slides, budgets=[1])
    bucket = result["small_lesion"]["0.5-5mm2"]
    assert bucket["lesions"] == 2
    assert bucket["detected"] == 1
    assert bucket["covered_missed"] == 1
    assert bucket["no_cover"] == 0


def test_h13_no_threshold_within_budget_returns_empty_detection() -> None:
    slides = [_slide("S1", [(2.0, 0), (2.0, 0), (1.0, 1)],
                     lesion_area={1: 3.0}, cover={1: 4})]
    result = FROC.evaluate_slides(slides, budgets=[1, 2])

    budget_1 = result["froc_by_budget"][0]
    assert budget_1["threshold"] is None
    assert budget_1["lesions_detected"] == 0
    assert budget_1["lesion_sens"] == 0.0

    op = result["operating_point_1fp"]
    assert op["threshold"] is None
    assert op["lesions_detected"] == 0
    assert op["fp_total"] == 0
    assert op["lesion_sens"] == 0.0

    bucket = result["small_lesion"]["0.5-5mm2"]
    assert bucket["detected"] == 0
    assert bucket["covered_missed"] == 1

    budget_2 = result["froc_by_budget"][1]
    assert budget_2["lesions_detected"] == 1


def test_m17_nan_and_inf_scores_raise_value_error_naming_slide() -> None:
    nan_slides = [_slide("SLIDE-NAN", [(float("nan"), 1)])]
    with pytest.raises(ValueError, match="SLIDE-NAN"):
        FROC.sweep(nan_slides)
    with pytest.raises(ValueError, match="SLIDE-NAN"):
        FROC.evaluate_slides(nan_slides)
    inf_slides = [_slide("SLIDE-INF", [(float("inf"), 1)])]
    with pytest.raises(ValueError, match="SLIDE-INF"):
        FROC.sweep(inf_slides)


def test_l3_zero_slides_raise_clear_error() -> None:
    with pytest.raises(ValueError, match="zero slides"):
        FROC.evaluate_slides([])
    with pytest.raises(ValueError, match="zero slides"):
        FROC.topk_curve([], 0)


def test_l3_main_lists_missing_slides_when_no_predictions(tmp_path: Path, monkeypatch) -> None:
    csv_path = tmp_path / "list.csv"
    csv_path.write_text("slide_id,label,use\nS1,1,dev\nS2,0,dev\n", encoding="utf-8")
    monkeypatch.setattr(FROC, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(FROC, "build_slide", lambda sid, label, probs: None)
    monkeypatch.setattr(sys, "argv", ["eval_froc_ab.py", "--group", "A"])
    with pytest.raises(ValueError) as excinfo:
        FROC.main()
    message = str(excinfo.value)
    assert "S1" in message and "S2" in message
