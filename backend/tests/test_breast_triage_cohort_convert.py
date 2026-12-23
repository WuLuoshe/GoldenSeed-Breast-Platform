"""Tests for the public cohort table -> triage JSONL converter."""
from __future__ import annotations

import json
from pathlib import Path

from app.breast_triage import features
from app.breast_triage.cohort_convert import convert_rows, read_table, row_to_record, write_jsonl


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    lines = [",".join(header)] + [",".join(row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_pathology_label_mapping() -> None:
    assert row_to_record({"pathology": "MALIGNANT"})[0]["label"] == "malignant"
    assert row_to_record({"pathology": "BENIGN_WITHOUT_CALLBACK"})[0]["label"] == "benign"
    record, reason = row_to_record({"pathology": "UNKNOWN"})
    assert record is None and reason == "missing_label"


def test_descriptor_enums_are_normalized() -> None:
    row = {
        "patient_id": "P1",
        "mass_shape": "IRREGULAR",
        "mass_margin": "SPICULATED",
        "calc_type": "PLEOMORPHIC",
        "assessment": "5",
        "her2 status": "3+",
        "ki67": "30%",
        "pathology": "MALIGNANT",
    }
    record, _ = row_to_record(row)
    assert record["lesion"] == {
        "shape": "irregular",
        "margin": "spiculated",
        "calcification": "pleomorphic",
        "birads": "5",
    }
    assert record["receptors"] == {"her2_status": "3+", "ki67_percent": 30.0}
    assert record["age"] is None


def test_indistinct_and_fine_linear_calc_mapping() -> None:
    record, _ = row_to_record({
        "mass_margin": "ILL_DEFINED",
        "calc_type": "FINE_LINEAR_BRANCHING",
        "assessment": "4B",
        "pathology": "BENIGN",
    })
    assert record["lesion"]["margin"] == "indistinct"
    assert record["lesion"]["calcification"] == "fine_linear_branching"
    assert record["lesion"]["birads"] == "4B"


def test_bare_assessment_4_is_not_turned_into_subcategory() -> None:
    record, _ = row_to_record({"assessment": "4", "pathology": "MALIGNANT"})
    assert "birads" not in record["lesion"]


def test_convert_rows_skips_unlabelled_and_dedupes(tmp_path: Path) -> None:
    table = tmp_path / "mass.csv"
    _write_csv(
        table,
        ["patient_id", "mass_shape", "mass_margin", "assessment", "pathology"],
        [
            ["P1", "IRREGULAR", "SPICULATED", "5", "MALIGNANT"],
            ["P1", "IRREGULAR", "SPICULATED", "5", "MALIGNANT"],  # duplicate
            ["P2", "OVAL", "CIRCUMSCRIBED", "3", "BENIGN"],
            ["P3", "ROUND", "CIRCUMSCRIBED", "2", ""],  # no label
        ],
    )
    records, stats = convert_rows(read_table(table))
    assert stats["total"] == 4
    assert stats["kept"] == 2
    assert stats["benign"] == 1 and stats["malignant"] == 1
    assert stats["skipped_missing_label"] == 1
    assert stats["duplicate"] == 1
    assert {r["label"] for r in records} == {"benign", "malignant"}


def test_emitted_records_encode_to_fixed_16_dim_vector(tmp_path: Path) -> None:
    table = tmp_path / "calc.csv"
    _write_csv(
        table,
        ["patient_id", "calc_type", "assessment", "age", "pathology"],
        [
            ["C1", "PLEOMORPHIC", "4C", "52", "MALIGNANT"],
            ["C2", "COARSE", "3", "38", "BENIGN"],
        ],
    )
    records, _ = convert_rows(read_table(table))
    for record in records:
        vector, evidence = features.encode(record)
        assert len(vector) == 16
        assert all(isinstance(value, float) for value in vector)
        assert "lesion" in evidence["provided"] or "age" in evidence["provided"]


def test_write_jsonl_round_trips_for_retrain_loader(tmp_path: Path) -> None:
    from scripts.breast_triage_baseline import load_cohort

    table = tmp_path / "cmmd.csv"
    _write_csv(
        table,
        ["case_id", "age", "BI-RADS", "HER2", "Ki67", "pathology classification"],
        [["M1", "45", "4B", "positive", "25", "Malignant"]],
    )
    records, _ = convert_rows(read_table(table))
    output = tmp_path / "cohort.jsonl"
    write_jsonl(records, output)

    loaded_records, labels = load_cohort(output)
    assert len(loaded_records) == 1
    assert labels == [1]
    assert loaded_records[0]["age"] == 45
    assert loaded_records[0]["lesion"]["birads"] == "4B"
    assert loaded_records[0]["receptors"]["her2_status"] == "positive"
    assert loaded_records[0]["receptors"]["ki67_percent"] == 25.0

    # Every emitted line is valid JSON and carries the two top-level keys.
    for line in output.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        assert row["label"] in {"benign", "malignant"}
        assert {"age", "sex", "risk_factors", "lesion", "receptors", "label"} <= set(row)
