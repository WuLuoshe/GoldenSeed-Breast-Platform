"""Tests for the breast benign/malignant triage auxiliary hint module."""
import secrets
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("breast-triage")
    with pytest.MonkeyPatch.context() as env:
        passwords = {name: secrets.token_hex(24) for name in ("screener", "screener2", "admin", "clinician")}
        for name, password in passwords.items():
            env.setenv(f"{name.upper()}_PASSWORD", password)
        env.setenv("DATABASE_URL", "sqlite+aiosqlite:///" + (tmp / "app.db").as_posix())
        env.setenv("MIGRATION_DATABASE_URL", "sqlite+aiosqlite:///" + (tmp / "app.db").as_posix())
        env.setenv("OBJECT_MAP_KEY", "aa" * 32)
        env.setenv("RUNTIME_DIR", str(tmp))
        env.setenv("UPLOADS_PER_MIN", "100")
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "head")
        from app.main import app
        with TestClient(app) as client:
            assert client.get("/health").json() == {"status": "ok"}
            actors = {}
            for name in ("screener", "screener2", "admin", "clinician"):
                res = client.post("/v1/auth/token", json={"username": name, "password": passwords[name]})
                assert res.status_code == 200, res.text
                actors[name] = {"Authorization": "Bearer " + res.json()["access_token"]}
            yield client, actors


def _make_patient(client, actors, age=45, risk_factors=None):
    res = client.post(
        "/v1/patients",
        json={"age": age, "sex": "female", "risk_factors": risk_factors or {}, "is_simulated": True},
        headers=actors["screener"],
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _triage(client, actors, pid, payload, who="screener"):
    return client.post(f"/v1/patients/{pid}/breast-triage", json=payload, headers=actors[who])


def test_benign_leaning_case_is_suggested_benign(system):
    client, actors = system
    pid = _make_patient(client, actors, 34, {"prior_benign_biopsy": True, "palpable_mobile_lump": True})
    payload = {
        "age": 34,
        "sex": "female",
        "risk_factors": {"prior_benign_biopsy": True, "palpable_mobile_lump": True},
        "lesion": {"shape": "oval", "margin": "circumscribed", "calcification": "none", "birads": "3"},
    }
    res = _triage(client, actors, pid, payload)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["suggestion"] == "benign"
    assert body["benign_prob"] > body["malignant_prob"]
    rule_ids = {hit["rule_id"] for hit in body["rule_hits"]}
    assert {"R09_benign_morphology", "R11_birads_3"} <= rule_ids
    assert body["review_required"] is True
    assert body["disclaimer"]


def test_suspicious_case_is_flagged_suspicious(system):
    client, actors = system
    pid = _make_patient(
        client, actors, 52,
        {"family_history_breast_cancer": True, "skin_dimpling_or_retraction": True,
         "axillary_lymph_node_enlarged": True},
    )
    payload = {
        "age": 52,
        "sex": "female",
        "risk_factors": {
            "family_history_breast_cancer": True,
            "skin_dimpling_or_retraction": True,
            "axillary_lymph_node_enlarged": True,
        },
        "lesion": {
            "size_mm": 26,
            "shape": "irregular",
            "margin": "spiculated",
            "calcification": "pleomorphic",
            "skin_retraction": True,
            "lymph_node_enlarged": True,
            "birads": "5",
        },
        "receptors": {"her2_status": "3+", "ki67_percent": 30.0},
    }
    res = _triage(client, actors, pid, payload)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["suggestion"] == "suspicious"
    assert body["malignant_prob"] >= 0.65
    rule_ids = {hit["rule_id"] for hit in body["rule_hits"]}
    assert {"R01_spiculated_margin", "R02_pleomorphic_calcification",
            "R05_lymph_node_enlarged", "R07_birads_4c_5"} <= rule_ids


def test_empty_input_falls_back_to_indeterminate(system):
    client, actors = system
    pid = _make_patient(client, actors, 45, {})
    res = _triage(client, actors, pid, {})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["suggestion"] == "indeterminate"
    assert "lesion" in body["evidence"]["missing"]
    assert body["review_required"] is True


def test_probabilities_are_bounded_and_sum_to_one(system):
    client, actors = system
    pid = _make_patient(client, actors, 48, {})
    body = _triage(client, actors, pid, {"lesion": {"birads": "4B"}}).json()
    assert 0 <= body["benign_prob"] <= 1
    assert 0 <= body["malignant_prob"] <= 1
    assert abs(body["benign_prob"] + body["malignant_prob"] - 1) < 1e-9


def test_invalid_descriptor_enum_returns_422(system):
    client, actors = system
    pid = _make_patient(client, actors, 45, {})
    payload = {"lesion": {"margin": "not_a_margin"}}
    res = _triage(client, actors, pid, payload)
    assert res.status_code == 422


def test_unknown_patient_returns_404(system):
    client, actors = system
    res = _triage(client, actors, str(uuid4()), {})
    assert res.status_code == 404


def test_model_info_reports_fixed_feature_dimension(system):
    client, actors = system
    res = client.get("/v1/breast-triage/model-info", headers=actors["screener"])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["model"]["feature_count"] == len(body["feature_names"]) == 16
    assert body["band_thresholds"]["suspicious_probability"] == 0.65
    assert body["model"]["simulated"] is True


def test_dataset_status_reports_fallback_when_index_missing(system, monkeypatch, tmp_path):
    monkeypatch.setenv("DATASETS_PUBLIC_DIR", str(tmp_path))
    client, actors = system
    res = client.get("/v1/breast-triage/dataset-status", headers=actors["screener"])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["source"] == "synthetic_fallback"
    assert body["cbis_available"] is False
    assert body["cmmd_available"] is False


def test_triage_suggestion_does_not_overwrite_clinician_profile(system):
    client, actors = system
    pid = _make_patient(client, actors, 52, {"family_history_breast_cancer": True})
    _triage(client, actors, pid, {"lesion": {"birads": "5"}})
    profile = client.get(f"/v1/patients/{pid}/breast-profile", headers=actors["clinician"]).json()
    assert profile["lesion_nature"] == "pending"
    assert profile["is_initialized"] is False


def test_suggestion_is_recorded_in_audit(system):
    client, actors = system
    pid = _make_patient(client, actors, 45, {})
    _triage(client, actors, pid, {"lesion": {"birads": "3"}})
    audit = client.get(f"/v1/audit?target_id={pid}", headers=actors["admin"]).json()
    actions = {row["action"] for row in audit}
    assert "breast_triage_suggestion" in actions


def test_index_states(system, monkeypatch, tmp_path):
    monkeypatch.setenv("DATASETS_PUBLIC_DIR", str(tmp_path))
    client, actors = system
    path = tmp_path / "cmmd" / "series_index.json"
    path.parent.mkdir()
    for raw, state, count in [("{", "损坏", None), ("null", "格式错误", None),
                              ("[]", "空索引", 0), ("[1]", "可用", 1)]:
        path.write_text(raw, encoding="utf-8")
        body = client.get("/v1/breast-triage/dataset-status", headers=actors["screener"]).json()
        assert "缺失" in body["note"] and state in body["note"]
        assert body["cmmd_entries"] == count and body["cmmd_available"] == bool(count)
        assert body["source"] == ("public" if count else "synthetic_fallback")


def test_birads_six_requires_pathology_review(system):
    client, actors = system
    pid = _make_patient(client, actors)
    res = _triage(client, actors, pid, {"lesion": {"birads": "6"}})
    assert res.status_code == 200, res.text
    assert res.json()["suggestion"] == "suspicious"
    assert any(hit["rule_id"] == "R_birads_6" for hit in res.json()["rule_hits"])
