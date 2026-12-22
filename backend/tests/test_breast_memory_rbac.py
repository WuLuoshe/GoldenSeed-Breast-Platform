from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def api(tmp_path, monkeypatch):
    from app.auth import Actor, principal
    from app.breast_memory.routes import router
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "1")
    monkeypatch.delenv("AGENT_HINDSIGHT_URL", raising=False)
    app = FastAPI()
    app.include_router(router)
    user = [Actor("a", "admin")]
    app.dependency_overrides[principal] = lambda: user[0]

    def switch(role, key="a"):
        user[0] = Actor(key, role)

    with TestClient(app, base_url="http://testserver/v1/agent/memory/") as client:
        yield client, switch


def retain(client, bank, **kwargs):
    payload = dict(bank_id=bank, kind="experience", content="随访前核对预约", confirm_no_phi=True)
    return client.post("retain", json={**payload, **kwargs})


@pytest.mark.parametrize("role", ["clinician", "screener", "admin"])
def test_matrix(api, role):
    client, switch = api
    switch(role)
    own = [f"playbook:{role}", "shared_clinical_playbook", f"actor:{role}:a"]
    status = client.get("status").json()
    assert set(status["readable_banks"]) == {"public_education", *own}
    assert set(status["writable_banks"]) == set(own + (["public_education"] if role == "admin" else []))
    for bank in own:
        result = retain(client, bank)
        assert result.status_code == 201
    key = result.json()["id"]
    for other in {role, "admin", "screener", "clinician"}:
        switch(other, "b")
        assert client.get("items", params={"bank_id": own[-1]}).status_code == 403
        assert client.delete("items/" + key).status_code == 404
        assert retain(client, own[-1]).status_code == 403
        if other != role:
            assert client.post("recall", json={"query": "核对", "bank_ids": own[:1]}).status_code == 403
    switch(role)
    assert client.delete("items/" + key).json() == {"deleted": True}
    assert client.delete("items/" + key).status_code == 404


def test_patient(api):
    client, switch = api
    bank = "public_education"
    payload = {"bank_id": bank, "confirm_no_phi": True}
    for _ in range(2):
        assert retain(client, bank).status_code == 201
    assert client.post("reflect", json=payload).json()["created"] == 1
    switch("patient")
    items = client.get("items").json()["items"]
    assert [r["kind"] for r in items] == ["mental_model"]
    assert client.post("recall", json={"query": "核对"}).json()["items"] == items
    assert client.get("items?bank_id=playbook:admin").status_code == 403
    assert retain(client, bank).status_code == 403
    assert client.post("reflect", json=payload).status_code == 403
    assert client.delete("items/" + items[0]["id"]).status_code == 403
    feedback = {"signal": "helpful", "confirm_no_phi": True}
    assert client.post("feedback", json=feedback).status_code == 200
    assert client.post("feedback", json={**feedback, "request_id": str(uuid4())}).status_code == 200
    assert client.post("feedback", json={**feedback, "request_id": "13812345678"}).status_code == 422
    assert client.post("feedback", json={**feedback, "note": None}).status_code == 422


def test_strict_inputs(api):
    client, _ = api
    bank = "public_education"
    assert client.get("items?patient_id=x").status_code == 422
    assert retain(client, bank, patient_id="x").json()["detail"]["code"] == "MEMORY_PHI_REJECTED"
    assert retain(client, bank, kind="mental_model").status_code == 422
    for extra in [{"tags": ["姓名"]}, {"source": {"nested": [{"phone": "x"}]}},
                  {"confirm_no_phi": False}]:
        assert retain(client, bank, **extra).json()["detail"]["code"] == "MEMORY_PHI_REJECTED"
    assert client.post("reflect", json={"bank_id": bank}).json()["detail"]["code"] == "MEMORY_PHI_REJECTED"
