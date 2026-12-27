"""Synthetic source labels and missing categorical inputs."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from datasets import CAT_COLS, _encode, build_dataset, load_records
from labels import resolve_label


@pytest.mark.parametrize("missing", [None, "", " NaN ", "null", float("nan")])
def test_nested_profile_fills_missing_fields_without_overriding_values(missing):
    record = {"patient": {"id": "001", "age": 51}, "age": missing, "label": 1,
              "pcr_response": missing, "er_percent": missing,
              "breast_profile": {"pcr_response": "pending", "er_percent": 75}}
    assert build_dataset([record])[2] == []
    frame, labels, ids, _, _ = build_dataset([dict(record, pcr_response="non_pCR")])
    assert ids == ["001"] and labels.tolist() == [0]
    assert frame.loc[0, "age"] == 51 and frame.loc[0, "er_percent"] == 75
    record.update(pcr_response="N/A", breast_profile={"pcr_response": "pCR"})
    assert build_dataset([record])[2] == []


def test_missing_categories_share_one_bucket():
    df = pd.DataFrame({col: [np.nan, pd.NA, None, "held-out"] for col in CAT_COLS}, dtype=object)
    matrix, names = _encode(df, [0, 1, 2])
    assert [name for name in names if ":" in name] == [f"{col}:unknown" for col in CAT_COLS]
    np.testing.assert_array_equal(matrix[0], matrix[1])
    np.testing.assert_array_equal(matrix[0], matrix[2])


@pytest.mark.parametrize("key", ["label", "pcr_label", "final_label", "pcr"])
@pytest.mark.parametrize("value,expected", [(0, 0), (1, 1), ("0", 0), ("1.0", 1)])
def test_direct_binary_labels_take_precedence(key, value, expected):
    raw = {key: value, "rcb_grade": "I" if expected else "0"}
    label, reason = resolve_label(raw)
    assert label == expected and "沿用源标签" in reason


@pytest.mark.parametrize("value", [True, False, "true", "False"])
def test_boolean_label_is_not_replaced_by_pathology(value):
    label, reason = resolve_label({"label": value, "rcb_grade": "0"})
    assert label is None and "剔除" in reason


def test_csv_binary_labels_preserve_source_priority(tmp_path):
    source = tmp_path / "cases.csv"
    source.write_text("id,label,pcr_response,ypT,ypN\na,0,,ypT0,ypN0\nb,1,,ypT1,ypN0\n"
                      "c,,pCR,,\nd,1,pending,,\ne,1,non_pCR,,\n", encoding="utf-8")
    _, labels, ids, _, dropped = build_dataset(load_records(source))
    assert ids == ["a", "b", "c", "e"]
    assert labels.tolist() == [0, 1, 1, 0]
    assert [r["patient_id"] for r in dropped] == ["d"]


@pytest.mark.parametrize("key", ["pcr_response", "status"])
def test_csv_keeps_exclusion_status_even_with_valid_label(tmp_path, key):
    source = tmp_path / "cases.csv"
    source.write_text(f"id,{key},label\na,N/A,1\nb,NA,0\nc,,1\n", encoding="utf-8")
    _, y, ids, _, dropped = build_dataset(load_records(source))
    assert ids == ["c"] and y.tolist() == [1]
    assert [item["patient_id"] for item in dropped] == ["a", "b"]


def test_csv_stages_with_blank_cells_match_json(tmp_path):
    source = tmp_path / "cases.csv"
    source.write_text("id,ypT,ypN,rcb_grade\na,0,0,\nb,,,0\n", encoding="utf-8")
    for records in (load_records(source), [{"id": "a", "ypT": 0, "ypN": 0}, {"id": "b", "rcb_grade": 0}]):
        _, y, ids, _, dropped = build_dataset(records)
        assert ids == ["a", "b"] and y.tolist() == [1, 1] and not dropped


def test_numeric_receptors_with_missing_cells_match_across_formats(tmp_path):
    source = tmp_path / "cases.csv"
    source.write_text("id,er_status,label\na,1,1\nb,0,0\nc,,1\n", encoding="utf-8")
    for records in (load_records(source), [{"id": i, "label": 1, "er_status": value}
                                            for i, value in enumerate([1, 0, None])]):
        df, *_ = build_dataset(records)
        _, names = _encode(df, [0, 1, 2])
        assert [n for n in names if n.startswith("er_status:")] == [
            "er_status:negative", "er_status:positive", "er_status:unknown"]


def test_decimal_codes_keep_exclusions_and_patient_identifiers(tmp_path):
    source = tmp_path / "codes.csv"
    source.write_text("id,label,surgery_done,neoadjuvant_done,ypT,ypN,rcb_grade,er_status\n"
                      "a,1,0.0,,,,,\nb,0,,0.00,,,,\n"
                      "001.0,,,,0.0,0.00,,1.0\n1.0,,,,,,0.00,0.0\n", encoding="utf-8")
    frame, y, ids, _, dropped = build_dataset(load_records(source))
    assert ids == ["001.0", "1.0"] and y.tolist() == [1, 1]
    assert [row["patient_id"] for row in dropped] == ["a", "b"]
    _, names = _encode(frame, [0, 1])
    assert {"er_status:negative", "er_status:positive"} <= set(names)
    assert resolve_label({"ypT": "0.01", "ypN": "0"})[0] is None


def test_padded_missing_ids_cannot_split_one_patient(tmp_path):
    from tabular_baseline import _split

    source = tmp_path / "ids.csv"
    source.write_text("patient_id,case_code,label,split\nNA,001,1,train\n NA ,001,0,test\n", encoding="utf-8")
    for records in (load_records(source), [
        {"patient_id": " N/A ", "case_code": "001", "label": 1, "split": "train"},
        {"patient": {"patient_id": " NULL ", "id": "001"}, "label": 0, "split": "test"},
    ]):
        _, y, ids, splits, _ = build_dataset(records)
        assert ids == ["001", "001"]
        with pytest.raises(ValueError, match="patient_id overlap"):
            _split(splits, y, 0, .2, patient_ids=ids)


def test_padded_missing_fields_preserve_exclusions_and_literal_ids(tmp_path):
    source = tmp_path / "markers.csv"
    source.write_text("id,status,mp_grade,ypT,ypN\nNA001,, N/A ,0,0\n"
                      "0001, NA ,,0,0\n1, N/A ,,0,0\n001.0,, nan ,0,0\n", encoding="utf-8")
    _, y, ids, _, dropped = build_dataset(load_records(source))
    assert ids == ["NA001", "001.0"] and y.tolist() == [1, 1]
    assert [r["patient_id"] for r in dropped] == ["0001", "1"]


def test_missing_markers_match_across_csv_and_nested_json(tmp_path):
    source = tmp_path / "markers.csv"
    source.write_text("id,mp_grade,ypT,ypN,er_status,her2_status,molecular_subtype,neoadjuvant_regimen,split\n"
                      "001, N/A ,0,0,None,nan,null,<NA>,NA\n", encoding="utf-8")
    nested = {"patient": {"id": "001"}, "mp_grade": " N/A ", "ypT": 0, "ypN": 0,
              "breast_profile": {"er_status": "None", "her2_status": "nan",
                                 "molecular_subtype": "null"},
              "neoadjuvant_regimen": "<NA>", "split": "NA"}
    for records in (load_records(source), [nested]):
        frame, labels, ids, splits, dropped = build_dataset(records)
        assert ids == ["001"] and labels.tolist() == [1] and splits == [""] and not dropped
        _, names = _encode(frame, [0])
        assert all(f"{key}:unknown" in names for key in CAT_COLS)
    assert resolve_label(nested)[0] == 1
    assert resolve_label(dict(nested, status="N/A"))[0] is None


def test_discrete_categories_match_across_formats_with_missing_cells(tmp_path):
    source = tmp_path / "categories.csv"
    source.write_text("id,label,her2_status,grade,ct_stage,cn_stage\n"
                      "a,1,0,2.00,1,0\nb,0, NA ,,,\n", encoding="utf-8")
    for records in (load_records(source), [
        {"id": "a", "label": 1, "her2_status": 0, "grade": 2, "ct_stage": 1, "cn_stage": 0},
        {"id": "b", "label": 0, "grade": " N/A ", "ct_stage": " NA "},
    ]):
        frame, *_ = build_dataset(records)
        _, names = _encode(frame, [0, 1])
        for key, code in {"her2_status": "0", "grade": "2", "ct_stage": "1", "cn_stage": "0"}.items():
            assert {n for n in names if n.startswith(key + ":")} == {key + ":" + code, key + ":unknown"}
