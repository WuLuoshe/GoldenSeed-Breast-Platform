import pytest

from test_breast_triage import _make_patient, system


def test_access_and_status(system, monkeypatch):
    from app.auth import Actor, principal
    client, actors = system
    pid = _make_patient(client, actors)
    path = f"/v1/patients/{pid}/pcr-compare"
    payload = {"baseline": {}, "post": {"ypT": "ypT0"}}
    status = "/v1/breast-pcr/status"
    assert client.get(status).status_code == 401
    assert client.post(path, json=payload).status_code == 401
    for role in ("screener", "clinician", "admin"):
        info = client.get(status, headers=actors[role]).json()
        assert info["compare_ready"] and info["metrics"] is None
        assert client.post(path, headers=actors[role], json=payload).status_code == 200
    assert client.post(path, headers=actors["screener2"], json=payload).status_code == 404
    monkeypatch.setitem(client.app.dependency_overrides, principal, lambda: Actor("pt", "patient", pid))
    assert client.get(status).status_code == 403
    assert client.post(path, json=payload).status_code == 403


def test_compare_is_read_only(system):
    client, actors = system
    pid = _make_patient(client, actors)
    path = f"/v1/patients/{pid}"
    headers = actors["clinician"]
    profile = path + "/breast-profile"
    assert client.put(profile, headers=headers, json={
        "lesion_nature": "malignant", "management_stage": "stage2_malignant",
        "pcr_response": "pending",
    }).status_code == 200
    before = client.get(profile, headers=headers).json()
    for marker in "<>≤≥":
        payload = {"baseline": {"er_percent": marker + "10%", "ki67_percent": 30},
                   "post": {"er_percent": 15, "ki67_percent": 0, "ypT": "ypT0",
                            "response_text": "pCR"}}
        result = client.post(path + "/pcr-compare", headers=headers, json=payload)
        assert result.status_code == 200, result.text
        body = result.json()
        rows = {r["field"]: r for r in body["rows"]}
        assert rows["er_percent"]["baseline"] == marker + "10%"
        assert rows["er_percent"]["change"] == "含限定符，待核对"
        assert "Δ" not in rows["er_percent"]["note"]
        assert rows["ki67_percent"]["change"] == "减少"
        assert "ypT" not in rows and body["post_only"][0]["post"] == "ypT0"
        assert body["disclaimer"] and body["patient_id"] == pid
    for invalid in ({"ypT": "T1"}, {"er_percent": True}, {"ki67_percent": "101%"},
                    {"pcr_response": "pCR"}, {"grade": []}):
        assert client.post(path + "/pcr-compare", headers=headers,
                           json={"baseline": invalid, "post": {}}).status_code == 422
    assert client.get(profile, headers=headers).json() == before


@pytest.mark.parametrize("text", ["ER: 阴性，HER2: 0", "PR: 阴性，HER2: 1+",
                                  "ER: 阴性，PR: 阴性，HER2: 2+，FISH待查"])
def test_incomplete_receptors_do_not_imply_triple_negative(text):
    from app.breast_rules import extract, infer_subtype
    assert infer_subtype(extract(text))[0] == "unknown"


def test_report_fields(system):
    client, actors = system
    text = "浸润性癌，组织学分级：II级，T2N1M0，ER：阳性 90%，PR：阴性，HER2：1+，Ki-67：<10%"
    res = client.post("/v1/workflow/report-fields", headers=actors["screener"], json={"text": text})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["er_percent_raw"] == "90%" and data["ki67_raw"] == "<10%"
    assert data["evidence"]["er"] == "ER：阳性 90%"
    assert data["histologic_grade"] == "II" and data["clinical_stage"] == "II"
    assert data["derived_subtype"] == "unknown" and data["subtype_reason"]
