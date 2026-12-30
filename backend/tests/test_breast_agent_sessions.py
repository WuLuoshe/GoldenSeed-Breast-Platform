import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

URL = "/v1/agent/sessions"
YES = {"confirm_no_phi": True}
MSG = dict(YES, role="user", content="BI-RADS 3，HER2，3个月复查")


@pytest.fixture
def api(tmp_path, monkeypatch):
    from app.auth import Actor, principal
    from app.breast_agent.session_routes import router

    path = tmp_path / "sessions.db"
    monkeypatch.setenv("AGENT_SESSIONS_PATH", str(path))
    app = FastAPI()
    app.include_router(router)
    owner = [Actor("a", "patient", "shared")]
    app.dependency_overrides[principal] = lambda: owner[0]

    def switch(key, role):
        owner[0] = Actor(key, role, "shared")

    with TestClient(app) as client:
        yield client, switch, path


def create(client, **values):
    result = client.post(URL, json={**YES, **values})
    assert result.status_code == 201, result.text
    return URL + "/" + result.json()["id"]


def error(response, status, code):
    assert response.status_code == status
    assert response.json()["detail"]["code"] == code


def test_history(api):
    c, _, path = api
    assert c.get(URL).json() == {"items": [], "total": 0}
    error(c.get(URL + "/" + str(uuid4())), 404, "NOT_FOUND")
    assert not path.exists()
    first = create(c)
    before = c.get(first).json()
    assert before["title"] == "新对话"
    second = create(c, title="  ＨＥＲ２  \u200b 随访 ")
    assert c.get(second).json()["title"] == "HER2 随访"
    for role in ("user", "assistant"):
        result = c.post(first + "/messages", json=dict(MSG, role=role))
        assert result.status_code == 201
    detail = c.get(first).json()
    assert detail["updated_at"] > before["updated_at"]
    assert detail["message_count"] == 2
    assert [m["ordinal"] for m in detail["messages"]] == [1, 2]
    for offset, url in enumerate([first, second]):
        page = c.get(URL, params={"limit": 1, "offset": offset}).json()
        assert page["total"] == 2 and len(page["items"]) == 1
        assert url.endswith(page["items"][0]["id"])
    assert c.delete(first).json() == {"deleted": True}
    error(c.delete(first), 404, "NOT_FOUND")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert not db.execute("SELECT * FROM agent_session_messages").fetchall()


def test_private(api):
    c, switch, _ = api
    url = create(c)
    for key, role in [("b", "patient"), ("a", "admin"), ("a", "clinician"), ("b", "admin")]:
        switch(key, role)
        assert c.get(URL).json()["total"] == 0
        error(c.get(url), 404, "NOT_FOUND")
        error(c.post(url + "/messages", json=MSG), 404, "NOT_FOUND")
        error(c.delete(url), 404, "NOT_FOUND")
    switch("a", "patient")
    assert c.get(url).json()["messages"] == []


@pytest.mark.parametrize("text", ["姓名", "护照", "名 字", "138 1234 5678", "１２３４５６７８",
                                  "demo-breast-test", str(uuid4()), "https://example.org",
                                  "@", "患者\u200bID", "a@example.org", "身份证",
                                  "010-1234-5678", "138/1234/5678", "138,1234,5678",
                                  "(010) 1234 5678", "110105 1990 0101 1234",
                                  "abcdefab e29b 41d4 a716 abcdefabcdef",
                                  "138\u301c1234\u301c5678", "138\u2e3a1234\u2e3a5678",
                                  "姓\u0301名", "身分證", "電話 02-2345-6789", "名字：张三"])
def test_privacy(api, text):
    c, _, _ = api
    url = create(c)
    for response in (c.post(URL, json=dict(YES, title=text)),
                     c.post(url + "/messages", json=dict(MSG, content=text))):
        error(response, 422, "SESSION_PHI_REJECTED")
        assert text not in response.text


def test_contract(api):
    c, _, _ = api
    url = create(c, title="a" * 80) + "/messages"
    error(c.post(URL, json={}), 422, "SESSION_PHI_REJECTED")
    error(c.post(url, json=dict(MSG, confirm_no_phi=False)), 422, "SESSION_PHI_REJECTED")
    error(c.get(URL + "?patient_id=x"), 422, "SESSION_PHI_REJECTED")
    assert c.get(URL + "?limit=51").status_code == 422
    for data in [dict(YES, patient_id="x"), dict(YES, title="a"*81), {"confirm_no_phi": 1}]:
        assert c.post(URL, json=data).status_code == 422
    for data in [dict(MSG, patient_id="x"), dict(MSG, content="a"*2001), dict(MSG, role="system")]:
        assert c.post(url, json=data).status_code == 422
    assert c.post(url, json=dict(MSG, content="a"*2000)).status_code == 201


def test_limits(api):
    c, switch, _ = api
    url = [create(c) for _ in range(50)][0] + "/messages"
    error(c.post(URL, json=YES), 409, "SESSION_LIMIT_EXCEEDED")
    for i in range(50):
        assert c.post(url, json=MSG).json()["ordinal"] == i + 1
    error(c.post(url, json=MSG), 409, "SESSION_LIMIT_EXCEEDED")
    switch("b", "patient")
    create(c)


@pytest.mark.parametrize("bad", ["version", "tables", "corrupt", "demo.db", "AGENT_KB_PATH", "AGENT_MEMORY_PATH"])
def test_unavailable(api, bad, monkeypatch):
    c, _, path = api
    if bad.startswith("AGENT"):
        monkeypatch.setenv(bad, str(path))
    elif bad == "demo.db":
        monkeypatch.setenv("AGENT_SESSIONS_PATH", str(path.with_name(bad)))
    elif bad == "corrupt":
        path.write_bytes(b"invalid sqlite")
    else:
        with closing(sqlite3.connect(path)) as db:
            db.execute("PRAGMA user_version=2" if bad == "version" else "CREATE TABLE unrelated(x)")
    error(c.get(URL), 503, "SESSION_STORE_UNAVAILABLE")
    error(c.post(URL, json=YES), 503, "SESSION_STORE_UNAVAILABLE")
