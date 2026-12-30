"""Regression checks for clinical review, follow-up and workflow inputs."""
import base64
from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image
import pytest

from test_breast_triage import _make_patient, system


@pytest.mark.parametrize("profile", [
    dict(lesion_nature="benign", pcr_response="pCR"),
    dict(lesion_nature="malignant", molecular_subtype="TNBC", recurrence_risk_score=.24),
    dict(lesion_nature="malignant", pcr_response="non_pCR", ki67_percent=30, recurrence_risk_level="low"),
])
def test_pending_patient_guidance(system, profile):
    from app.breast_routes import _build_patient_view
    view = _build_patient_view("p", profile)
    assert view["requires_manual_review"] and view["review_status"] == "pending_review"
    assert view["conflict_warnings"] == []
    assert view["patient_guidance"].pathway == "pending"
    assert "待医生进一步复核确认" in view["patient_guidance"].headline
    warning = _build_patient_view("p", dict(lesion_nature="malignant", her2_status="2+"))
    assert not warning["requires_manual_review"] and warning["review_status"] == "clinician_signed"


def test_risk_boundaries(system):
    from app.breast_guard import evaluate_clinical_conflicts, risk_level
    from app.breast_routes import calculate_recurrence_risk
    assert [risk_level(x) for x in (.24, .25, .54, .55)] == ["low", "medium", "medium", "high"]
    assert calculate_recurrence_risk("negative", "negative", "0", 0, "non_pCR") == ("high", .55)
    for x in (float("nan"), float("inf"), float("-inf")):
        assert risk_level(x) == "unknown"
        assert calculate_recurrence_risk("negative", "negative", "0", x) == ("unknown", None)
    warnings, _ = evaluate_clinical_conflicts(dict(
        pcr_response="pCR", recurrence_risk_score=.55, recurrence_risk_level="medium"))
    assert {w.code for w in warnings} == {"PCR_HIGH_RISK_CONFLICT", "RISK_LEVEL_SCORE_MISMATCH"}


def test_recurring_and_obsolete_plans(system):
    client, actors = system
    pid = _make_patient(client, actors)
    headers = actors["clinician"]
    profile = f"/v1/patients/{pid}/breast-profile"
    workflow = f"/v1/workflow/patients/{pid}"
    assert client.put(profile, headers=headers, json={"lesion_nature": "benign"}).status_code == 200

    def create(frequency):
        result = client.post(workflow + "/events", headers=headers, json=dict(
            kind="followup_plan", title="plan", date="2028-01-01T00:00:00Z", request_id=str(uuid4()),
            tasks=[dict(title="visit", frequency=frequency)]))
        assert result.status_code == 201, result.text
        return result.json()["id"]

    recurring, once, manual = create("daily"), create("once"), create("once")
    assert client.post(f"/v1/followups/{recurring}/complete", headers=headers).status_code == 409
    assert client.post(f"/v1/followups/{once}/complete", headers=headers).status_code == 200
    assert client.put(profile, headers=headers, json={"lesion_nature": "malignant"}).status_code == 200
    assert client.post(f"/v1/followups/{manual}/complete", headers=headers).status_code == 409
    assert client.post(workflow + "/events", headers=headers, json=dict(
        kind="feedback", title="late", related_id=recurring)).status_code == 409
    plans = client.get(f"/v1/patients/{pid}/followup-plans", headers=headers).json()
    assert {p["id"]: p["status"] for p in plans} == {
        once: "completed", recurring: "planned", manual: "planned"}


def test_attachments(system, monkeypatch):
    from app import breast_workflow
    client, actors = system
    pid = _make_patient(client, actors)
    url = f"/v1/workflow/patients/{pid}"
    headers = actors["clinician"]

    def upload(mime, data):
        return client.post(url + "/events", headers=headers, json=dict(
            kind="document", title="file", mime=mime, content=base64.b64encode(data).decode()))

    for fmt, mime in [("PDF", "application/pdf"), ("JPEG", "image/jpeg"), ("PNG", "image/png")]:
        buf = BytesIO()
        Image.new("RGB", (16, 16)).save(buf, fmt)
        data = buf.getvalue()
        event = upload(mime, data)
        assert event.status_code == 201, event.text
        file = client.get(url + "/files/" + event.json()["id"], headers=headers)
        assert file.content == data and file.headers["content-disposition"] == "attachment"
        assert upload(mime, data[:-12]).status_code == 422
    assert upload("application/pdf", b"%PDF-1.4\n%%EOF").status_code == 422
    assert upload("image/jpeg", data).status_code == 422
    monkeypatch.setattr(breast_workflow, "MAX_ATTACHMENT_PIXELS", 255)
    assert upload("image/png", data).status_code == 422


def test_strict_grades_and_pain(system):
    client, actors = system
    pid = _make_patient(client, actors)
    headers = actors["clinician"]
    for field, maximum in [("grade", 3), ("mp_grade", 5)]:
        for value in [True, False, 1.5, 2.0, 0, maximum + 1, "-1", "99", "NaN", "Inf", "garbage"]:
            result = client.post(f"/v1/patients/{pid}/pcr-compare", headers=headers,
                                 json={"baseline": {}, "post": {field: value}})
            assert result.status_code == 422, (field, value, result.text)
        for value in [1, maximum, " ii ", "Ⅲ", " g1 ", "2级", "3"] + (["mp5", "Ⅴ", "IV"] if maximum == 5 else []):
            result = client.post(f"/v1/patients/{pid}/pcr-compare", headers=headers,
                                 json={"baseline": {}, "post": {field: value}})
            assert result.status_code == 200, (field, value, result.text)
    for pain, status in [(True, 422), (False, 422), (0, 201), (10, 201)]:
        assert client.post(f"/v1/workflow/patients/{pid}/events", headers=headers, json=dict(
            kind="symptom", title="pain", pain=pain)).status_code == status


def test_ci_staff_password_examples():
    ci = (Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml").read_text(encoding="utf8")
    values = re.findall(r"^\s*(?:SCREENER2?|CLINICIAN|ADMIN)_PASSWORD: (\S+)$", ci, re.M)
    assert len(set(values)) == 4 and all(len(v.encode()) >= 24 for v in values)
