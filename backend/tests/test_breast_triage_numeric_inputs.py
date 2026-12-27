"""Synthetic checks for numeric inputs before clipping and binarization."""
import json

import pytest
from pydantic import ValidationError

from app.breast_triage import features
from app.breast_triage.cohort_convert import row_to_record
from app.breast_triage.models import BreastTriageIn


@pytest.mark.parametrize("section,field", [("lesion", "size_mm"), ("receptors", "ki67_percent")])
@pytest.mark.parametrize("value", [True, False])
def test_request_rejects_boolean_measurements(section, field, value):
    with pytest.raises(ValidationError, match=field):
        BreastTriageIn.model_validate_json(json.dumps({section: {field: value}}))


@pytest.mark.parametrize("section,field,value", [
    ("lesion", "size_mm", "200.000000000000001"),
    ("receptors", "ki67_percent", "100.000000000000001"),
    ("receptors", "ki67_percent", "-1e-999"),
    ("lesion", "size_mm", "sNaN"),
])
def test_request_checks_string_bounds_before_rounding(section, field, value):
    with pytest.raises(ValidationError, match=field):
        BreastTriageIn.model_validate_json(json.dumps({section: {field: value}}))


@pytest.mark.parametrize("value", [None, 0, 25.5, "25.5", "1e2", "0e9999999999999999999", 100])
def test_request_keeps_valid_measurements(value):
    request = BreastTriageIn.model_validate_json(json.dumps({
        "lesion": {"size_mm": value}, "receptors": {"ki67_percent": value},
    }))
    expected = None if value is None else float(value)
    assert request.lesion.size_mm == request.receptors.ki67_percent == expected


@pytest.mark.parametrize("age,ki67", [
    ("-1", "-30%"), ("40-50", "<25%"), ("1e3", "1e3"),
    ("120.000000000000001", "100.000000000000001%"),
])
def test_import_does_not_extract_an_unrelated_number(age, ki67):
    row, _ = row_to_record({"pathology": "BENIGN", "age": age, "ki67": ki67})
    assert row["age"] is None
    assert "ki67_percent" not in row["receptors"]


@pytest.mark.parametrize("field,maximum", [("age", 120), ("ki67_percent", 100)])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, True, "30", "above"])
def test_encoder_rejects_invalid_numbers_before_transform(field, maximum, value):
    record = dict(age=None, risk_factors={}, lesion={}, receptors={})
    target = record if field == "age" else record["receptors"]
    target[field] = maximum + 1 if value == "above" else value
    with pytest.raises(ValueError, match=field):
        features.encode(record)


@pytest.mark.parametrize("age,ki67,expected", [("0", "0%", (-0.6, 0)), ("120.0", "100 %", (1, 1))])
def test_numeric_endpoints(age, ki67, expected):
    row, _ = row_to_record({"pathology": "BENIGN", "age": age, "ki67": ki67})
    assert row["receptors"]["ki67_percent"] == float(ki67.rstrip(" %"))
    vector, _ = features.encode(row)
    assert (vector[0], vector[-1]) == expected
