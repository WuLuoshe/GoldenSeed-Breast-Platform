"""Exercise the actual wire representation, without rounding in the test client."""
import pytest
from pydantic import ValidationError

from test_breast_triage import _make_patient, system


@pytest.mark.parametrize("method,route,body", [
    ("POST", "breast-triage", '{"receptors":{"ki67_percent":100.000000000000001}}'),
    ("POST", "breast-triage", '{"lesion":{"size_mm":200.000000000000001}}'),
    ("POST", "breast-triage", '{"lesion":{"size_mm":-1e-999}}'),
    ("PUT", "breast-profile", '{"ki67_percent":100.000000000000001}'),
    ("PUT", "breast-profile", '{"recurrence_risk_score":1.0000000000000001}'),
    ("PUT", "breast-profile", '{"pr_percent":false}'),
    ("PUT", "breast-profile", '{"er_percent":"-1e-999"}'),
    ("POST", "pcr-compare", '{"baseline":{"ki67_percent":100.000000000000001},"post":{}}'),
    ("POST", "pcr-compare", '{"baseline":{},"post":{"pr_percent":-1e-999}}'),
])
def test_reject_before_rounding(system, method, route, body):
    client, actors = system
    path = f"/v1/patients/{_make_patient(client, actors)}"
    headers = {**actors["clinician"], "Content-Type": "application/json"}
    result = client.request(method, f"{path}/{route}", headers=headers, content=body)
    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "VALIDATION_ERROR"
    if method == "PUT":
        assert not client.get(path + "/breast-profile", headers=headers).json()["is_initialized"]


def test_raw_model_json():
    from app.breast_triage.models import BreastTriageIn

    with pytest.raises(ValidationError, match="ki67_percent"):
        BreastTriageIn.model_validate_json(b'{"receptors":{"ki67_percent":100.000000000000001}}')


def test_strict_profile_output_preserves_json_uuid_and_datetime():
    from app.breast_routes import BreastProfileOut

    profile = BreastProfileOut.model_validate_json(
        '{"patient_id":"00000000-0000-4000-8000-000000000001",'
        '"updated_at":"2026-12-27T00:00:00Z","ki67_percent":0.25}', strict=True
    )
    assert profile.updated_at.year == 2026
    assert profile.ki67_percent == .25


def test_valid_measurements_round_trip(system):
    client, actors = system
    path = f"/v1/patients/{_make_patient(client, actors)}"
    headers = {**actors["clinician"], "Content-Type": "application/json"}
    profile = client.put(path + "/breast-profile", headers=headers,
                         content='{"ki67_percent":1e2,"pr_percent":2.25,"er_percent":"4.1"}')
    assert profile.status_code == 200
    assert profile.json()["ki67_percent"] == 100
    saved = client.get(path + "/breast-profile", headers=headers).json()
    assert saved["pr_percent"] == 2.25 and saved["er_percent"] == 4.1
    assert client.post(path + "/breast-triage", headers=headers, content=(
        '{"receptors":{"ki67_percent":100.0},"lesion":{"size_mm":200.0}}'
    )).status_code == 200
    assert client.post(path + "/pcr-compare", headers=headers, content=(
        '{"baseline":{"er_percent":"<15%","grade":2},"post":{"er_percent":0.125}}'
    )).status_code == 200
