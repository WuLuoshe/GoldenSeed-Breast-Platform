import hashlib
import json
import sys

import numpy as np
import pytest

from app.breast_triage import features
from scripts import breast_triage_baseline as b


def test_pre_diagnosis_excludes_pathology():
    record = dict(age=44, risk_factors={}, lesion={"birads": "6"},
                  receptors={"her2_status": "3+", "ki67_percent": 25})
    assert features.encode(record)[0][-3:] == [1, 1, 1]
    assert not {"birads_high", "her2_positive", "ki67_high"}.intersection(
        features.PRE_DIAGNOSIS_FEATURE_NAMES)
    assert features.extract_pre_diagnosis(record) == features.encode(record)[0][:-3]


@pytest.fixture
def train(tmp_path, monkeypatch):
    cohort = tmp_path / "train.jsonl"
    artifact = tmp_path / "model.json"
    manifest = tmp_path / "source.json"
    external = tmp_path / "ext.jsonl"
    rows = [dict(patient_id=f"P{i}", age=40+i, label="malignant" if i % 2 else "benign")
            for i in range(12)]

    def run(*, source="public_cohort", missing=False, allow=False, ext=None, **changes):
        if missing:
            rows[0].pop("patient_id", None)
            rows[0]["case_id"] = "case-only"
        cohort.write_text("\n".join(map(json.dumps, rows)), encoding="utf8")
        args = ["train", "--cohort", str(cohort), "--artifact", str(artifact), "--folds", "2"]
        if source:
            info = dict(source_type=source, dataset_name="fixture", license_or_approval="fixture",
                        label_source="fixture", sha256=hashlib.sha256(cohort.read_bytes()).hexdigest())
            manifest.write_text(json.dumps(info | changes), encoding="utf8")
            args.extend(["--provenance-manifest", str(manifest)])
        if allow:
            args.append("--allow-ungrouped")
        if ext:
            external.write_text("\n".join(json.dumps(r | {"patient_id": f"{ext}{i}"})
                                          for i, r in enumerate(rows)), encoding="utf8")
            args.extend(["--external", str(external)])
        monkeypatch.setattr(sys, "argv", args)
        b.main()
        return json.loads(artifact.read_text(encoding="utf8"))

    monkeypatch.setattr(b, "fit", lambda X, y: (np.zeros(X.shape[1]), 0, 0, 1))
    return run


@pytest.mark.parametrize("changes", [{"source": None}, {"source": "synthetic"},
                                     {"sha256": "0"*64}, {"license_or_approval": " "},
                                     {"label_source": ""}])
def test_unverified_stays_simulated(train, changes, capsys):
    result = train(**changes)
    assert result["simulated"] and result["trained_on"].startswith("unverified:")
    assert "WARNING" in capsys.readouterr().err


def test_verified_and_frozen_thresholds(train, monkeypatch):
    monkeypatch.setattr(b, "cross_validate", lambda X, y, *a: (0.2 + y * 0.6, [], {}))
    result = train(ext="E")
    assert result["simulated"] is False
    assert result["trained_on"] == "public-cohort:fixture"
    assert result["provenance"]["verified"]
    assert len(result["provenance"]["sha256"]) == 64
    ext = result["external_validation"]
    for key in ("at_youden", "at_sensitivity_0_95"):
        assert ext["metrics"][key]["threshold"] == result["holdout_metrics"][key]["threshold"]
        assert ext["exploratory_external_retuned"][key]["threshold"] == 0.5
        assert ext["metrics"][key]["threshold"] != 0.5
    assert ext["metrics"]["at_youden"]["sensitivity"] == 0


def test_formal_grouping_and_override(train):
    with pytest.raises(SystemExit, match="patient_id"):
        train(missing=True)
    result = train(missing=True, allow=True)
    assert result["training"]["ungrouped_records"] == 1
    assert result["simulated"] is True


def test_high_sensitivity_threshold_maximizes_specificity():
    prob = np.array([0.1, 0.2, 0.3, 0.6, 0.8, 0.9])
    y = np.array([0, 0, 0, 1, 1, 1])
    threshold = b.high_sensitivity_threshold(prob, y, target=0.95)
    assert threshold == pytest.approx(0.6)
    stats = b.metrics_at(prob, y, threshold)
    assert stats["sensitivity"] == 1.0
    assert stats["specificity"] == 1.0


def test_overlap_rejected(train):
    with pytest.raises(SystemExit, match="overlap"):
        train(ext="P")


def test_cluster_draws_keep_patient_rows_together(monkeypatch):
    draws = []
    monkeypatch.setattr(b, "rank_auc", lambda prob, y: draws.append(prob.tolist()))
    b.bootstrap_ci(np.array([0.1, 0.2, 0.3]), np.array([0, 1, 1]), 0.5,
                   rounds=30, keys=["A", "A", "B"])
    assert draws and any(len(draw) == 4 for draw in draws)
    assert all(draw.count(0.1) == draw.count(0.2) for draw in draws)
