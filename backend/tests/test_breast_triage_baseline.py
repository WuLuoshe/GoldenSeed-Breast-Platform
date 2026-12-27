"""Tests for the grouped split, the metric block and the lesion-level dedup."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from app.breast_triage.cohort_convert import convert_rows, read_table
from scripts.breast_triage_baseline import (
    build_folds,
    brier_score,
    calibration_table,
    group_keys,
    high_sensitivity_threshold,
    load_cohort,
    main,
    metrics_at,
    rank_auc,
    youden_threshold,
)


# ------------------------------------------------------------------ split guards
def test_folds_never_place_one_patient_in_two_folds() -> None:
    # 6 patients, unequal row counts, as CBIS-DDSM actually looks.
    keys = ["p1"] * 3 + ["p2"] * 1 + ["p3"] * 2 + ["p4"] * 4 + ["p5"] * 1 + ["p6"] * 2
    folds = build_folds(keys, k=3, seed=42)
    owner: dict[int, int] = {}
    for fold_index, fold in enumerate(folds):
        for row in fold:
            assert row not in owner, "a row was assigned twice"
            owner[row] = fold_index
    assert len(owner) == len(keys)

    for patient in set(keys):
        folds_of_patient = {owner[i] for i, key in enumerate(keys) if key == patient}
        assert len(folds_of_patient) == 1, f"{patient} straddles folds"


def test_folds_are_reasonably_balanced() -> None:
    keys = [f"p{i}" for i in range(30)]
    folds = build_folds(keys, k=5, seed=7)
    sizes = [len(fold) for fold in folds]
    assert sum(sizes) == 30
    assert max(sizes) - min(sizes) <= 1


def test_folds_are_deterministic_for_a_fixed_seed() -> None:
    keys = [f"p{i}" for i in range(20)]
    first = [fold.tolist() for fold in build_folds(keys, 4, seed=11)]
    second = [fold.tolist() for fold in build_folds(keys, 4, seed=11)]
    assert first == second


def test_rows_without_patient_id_are_never_grouped() -> None:
    records = [{"patient_id": None}, {"patient_id": None}, {"patient_id": "p1"}]
    keys, ungrouped = group_keys(records)
    assert ungrouped == 2
    assert keys[0] != keys[1]


# ---------------------------------------------------------------------- metrics
def test_metrics_at_perfect_separation() -> None:
    prob = np.array([0.9, 0.1, 0.8, 0.2])
    y = np.array([1.0, 0.0, 1.0, 0.0])
    stats = metrics_at(prob, y, 0.5)
    assert stats["sensitivity"] == 1.0
    assert stats["specificity"] == 1.0
    assert stats["ppv"] == 1.0
    assert stats["npv"] == 1.0
    assert stats["accuracy"] == 1.0
    assert stats["confusion"] == {"tp": 2, "fp": 0, "tn": 2, "fn": 0}


def test_metrics_at_mixed_confusion_matrix() -> None:
    prob = np.array([0.4, 0.6, 0.7, 0.1])
    y = np.array([1.0, 1.0, 0.0, 0.0])
    stats = metrics_at(prob, y, 0.5)
    assert stats["confusion"] == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}
    assert stats["sensitivity"] == 0.5
    assert stats["specificity"] == 0.5
    assert stats["ppv"] == 0.5
    assert stats["npv"] == 0.5


def test_rank_auc_matches_known_value() -> None:
    prob = np.array([0.1, 0.4, 0.35, 0.8])
    y = np.array([0.0, 0.0, 1.0, 1.0])
    # pairs: (0.35>0.1) yes, (0.35>0.4) no, (0.8>0.1) yes, (0.8>0.4) yes -> 3/4
    assert rank_auc(prob, y) == pytest.approx(0.75)
    assert rank_auc(np.array([0.5, 0.6]), np.array([1.0, 1.0])) is None


def test_brier_score_range() -> None:
    prob = np.array([0.9, 0.1])
    y = np.array([1.0, 0.0])
    assert brier_score(prob, y) == pytest.approx(0.01)


def test_youden_picks_a_separating_threshold() -> None:
    prob = np.array([0.1, 0.2, 0.8, 0.9])
    y = np.array([0.0, 0.0, 1.0, 1.0])
    threshold, j = youden_threshold(prob, y)
    assert 0.2 < threshold <= 0.8
    assert j == pytest.approx(1.0)


def test_high_sensitivity_threshold_is_low_enough() -> None:
    prob = np.array([0.10, 0.30, 0.55, 0.80])
    y = np.array([0.0, 1.0, 1.0, 1.0])
    threshold = high_sensitivity_threshold(prob, y, target=1.0)
    assert threshold is not None
    assert metrics_at(prob, y, threshold)["sensitivity"] == 1.0


def test_calibration_table_counts_cover_every_row() -> None:
    prob = np.array([0.05, 0.15, 0.55, 0.95])
    y = np.array([0.0, 0.0, 1.0, 1.0])
    table = calibration_table(prob, y)
    assert sum(row["count"] for row in table) == len(prob)


# ----------------------------------------------------------------------- dedup
def test_same_lesion_in_two_views_collapses_to_one_row(tmp_path: Path) -> None:
    table = tmp_path / "mass.csv"
    table.write_text(
        "patient_id,abnormality id,left or right breast,image view,mass shape,mass margin,assessment,pathology\n"
        "P1,99,L,CC,IRREGULAR,SPICULATED,5,MALIGNANT\n"
        "P1,99,L,MLO,IRREGULAR,SPICULATED,5,MALIGNANT\n"
        "P2,7,R,CC,OVAL,CIRCUMSCRIBED,3,BENIGN\n",
        encoding="utf-8",
    )
    records, stats = convert_rows(read_table(table))
    assert stats["kept"] == 2
    assert stats["duplicate"] == 1
    assert {r["patient_id"] for r in records} == {"P1", "P2"}
    assert records[0]["lesion_id"] == "99"


def test_two_lesions_of_one_patient_are_kept_separately(tmp_path: Path) -> None:
    table = tmp_path / "calc.csv"
    table.write_text(
        "patient_id,abnormality id,calc type,assessment,pathology\n"
        "P1,1,PLEOMORPHIC,4C,MALIGNANT\n"
        "P1,2,COARSE,3,BENIGN\n",
        encoding="utf-8",
    )
    records, stats = convert_rows(read_table(table))
    assert stats["kept"] == 2
    assert stats["duplicate"] == 0


# ------------------------------------------------------------------- end to end
def _write_cohort(path: Path, patients: int = 6, rows_per_patient: int = 4, prefix: str = "P") -> None:
    lines = []
    for patient in range(patients):
        malignant = patient % 2 == 0
        lesion = (
            '{"shape": "irregular", "margin": "spiculated", "calcification": "pleomorphic", "birads": "5"}'
            if malignant
            else '{"shape": "oval", "margin": "circumscribed", "calcification": "none", "birads": "3"}'
        )
        for _ in range(rows_per_patient):
            lines.append(json.dumps({
                "patient_id": f"{prefix}{patient}",
                "age": 40 + patient,
                "sex": "unknown",
                "risk_factors": {},
                "lesion": json.loads(lesion),
                "receptors": {},
                "label": "malignant" if malignant else "benign",
            }, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_load_cohort_keeps_patient_id(tmp_path: Path) -> None:
    cohort = tmp_path / "cohort.jsonl"
    _write_cohort(cohort, patients=2, rows_per_patient=1)
    records, labels = load_cohort(cohort)
    assert [r["patient_id"] for r in records] == ["P0", "P1"]
    assert labels == [1, 0]


def test_main_writes_grouped_cv_metrics_to_the_artifact(tmp_path: Path, monkeypatch) -> None:
    cohort = tmp_path / "cohort.jsonl"
    external = tmp_path / "external.jsonl"
    artifact = tmp_path / "artifact.json"
    _write_cohort(cohort, patients=8, rows_per_patient=3)
    _write_cohort(external, patients=4, rows_per_patient=1, prefix="EXT")

    monkeypatch.setattr(sys, "argv", [
        "breast_triage_baseline",
        "--cohort", str(cohort),
        "--external", str(external),
        "--folds", "3",
        "--artifact", str(artifact),
    ])
    main()

    payload = json.loads(artifact.read_text(encoding="utf-8"))
    assert payload["simulated"] is True
    assert payload["training"]["patients"] == 8
    assert payload["training"]["folds"] == 3
    assert len(payload["weights"]) == payload["training"]["feature_count"] == 16

    metrics = payload["holdout_metrics"]
    assert {"auc", "brier", "at_youden", "calibration", "bootstrap_ci_95"} <= set(metrics)
    assert set(metrics["at_youden"]) >= {"sensitivity", "specificity", "ppv", "npv", "confusion"}
    assert metrics["at_youden"]["confusion"]["tp"] + metrics["at_youden"]["confusion"]["fn"] \
        == metrics["n_malignant"]
    assert sum(row["count"] for row in metrics["calibration"]) == metrics["n"]

    assert payload["cross_validation"]["summary"]["folds"] == 3
    assert len(payload["cross_validation"]["per_fold"]) == 3

    external_block = payload["external_validation"]
    assert external_block["cohort"] == "external.jsonl"
    assert external_block["metrics"]["n"] == 4