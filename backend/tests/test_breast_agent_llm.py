import json

import httpx
import pytest
from sqlalchemy import event

from test_breast_agent import case, system, ask, status, audits


@pytest.fixture(autouse=True)
def provider(monkeypatch):
    from app.breast_agent import llm
    for key, value in dict(ENABLED="yes", ALLOW_EXTERNAL="1", BASE_URL="https://example.invalid/v1/", API_KEY="fake", MODEL="demo").items():
        monkeypatch.setenv("AGENT_LLM_" + key, value)
    async def unexpected(*args):
        pytest.fail("unexpected provider call")
    monkeypatch.setattr(llm, "_post", unexpected)
    return llm


def reply(answer):
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"answer": answer})}}]})


def test_config(case, monkeypatch):
    assert status(case).json()["llm_configured"]
    assert ask(case, "胸痛").json()["mode"] == "refusal"
    monkeypatch.delenv("AGENT_LLM_API_KEY")
    assert not status(case).json()["llm_configured"]
    assert ask(case).json()["fallback_reason"] is None


def test_success(case, monkeypatch, provider):
    from app.db import engine
    active = set()
    def checkout(conn, *_):
        active.add(id(conn))
    def checkin(conn, *_):
        active.discard(id(conn))
    event.listen(engine.sync_engine, "checkout", checkout)
    event.listen(engine.sync_engine, "checkin", checkin)
    captured = []
    async def fake(url, headers, payload):
        captured.append((len(active), url, payload))
        return reply("请查看已保存的随访安排。")
    monkeypatch.setattr(provider, "_post", fake)
    try:
        out = ask(case, role="patient").json()
    finally:
        event.remove(engine.sync_engine, "checkout", checkout)
        event.remove(engine.sync_engine, "checkin", checkin)
    assert out["source"] == "llm" and not out["fallback_reason"]
    count, url, payload = captured[0]
    assert count == 0 and url == "https://example.invalid/v1/chat/completions"
    content = payload["messages"][1]["content"]
    assert set(json.loads(content)["evidence"]) == set("病变性质 管理阶段 需人工复核 档案已建立 已有随访计划 医生说明标题 医生说明摘要".split())
    assert all(word not in content for word in (case[2], "PRIVATE_NOTE", "TNBC", "er_status", "clinical_summary"))
    assert any(d["llm_used"] and d["request_id"] == out["request_id"] for d in audits(case))
    monkeypatch.setenv("AGENT_LLM_ENABLED", "off")
    baseline = ask(case, role="patient").json()
    for key in ("sections", "citations", "navigation"):
        assert out[key] == baseline[key]


@pytest.mark.parametrize("value,reason", [
    (httpx.ReadTimeout("timeout"), "TIMEOUT"), (httpx.ConnectError("offline"), "CONNECT_ERROR"),
    (httpx.ReadError("read"), "TRANSPORT_ERROR"), (httpx.Response(500), "HTTP_500"),
    (httpx.Response(200, text="bad"), "INVALID_OUTPUT"),
    (httpx.Response(200, json={"choices": [{"message": {"tool_calls": []}}]}), "PROVIDER_REJECTED"),
    (httpx.Response(200, json={"choices": [{"message": {"content": '{"answer":"回答","extra":1}'}}]}), "INVALID_OUTPUT"),
    (reply("已经确诊"), "GUARDRAIL_REJECTED"), (reply("没有问题"), "GUARDRAIL_REJECTED"),
    (reply("良性病变"), "GUARDRAIL_REJECTED"), (reply("共十次"), "GUARDRAIL_REJECTED"),
    (reply("共３次"), "GUARDRAIL_REJECTED"), (reply("请看https://example.org"), "GUARDRAIL_REJECTED"),
    (reply("<b>记录</b>"), "GUARDRAIL_REJECTED"), (reply("记录patient_id"), "GUARDRAIL_REJECTED"),
])
def test_fallback(case, monkeypatch, provider, value, reason):
    async def fake(*args):
        if isinstance(value, Exception):
            raise value
        return value
    monkeypatch.setattr(provider, "_post", fake)
    out = ask(case).json()
    assert out["source"] == "deterministic" and out["fallback_reason"] == "LLM_" + reason


@pytest.mark.parametrize("answer", ["受体结果", "没有问题", "复核备注", "三阴"])
def test_patient_guard(case, monkeypatch, provider, answer):
    async def fake(*args):
        return reply(answer)
    monkeypatch.setattr(provider, "_post", fake)
    out = ask(case, role="patient").json()
    assert out["fallback_reason"] == "LLM_GUARDRAIL_REJECTED"


def test_provider_race(case, monkeypatch, provider):
    *_, pid, _, db = case
    path = db.execute("pragma database_list").fetchone()[2]
    async def fake(*args):
        import sqlite3
        with sqlite3.connect(path) as writer:
            writer.execute("update patient set age=age+1 where id=?", (pid,))
        return reply("请查阅临床档案。")
    monkeypatch.setattr(provider, "_post", fake)
    before = audits(case)
    snapshot = status(case, "patient").json()["snapshot_id"]
    r = ask(case)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "AGENT_SNAPSHOT_CHANGED"
    assert status(case, "patient").json()["snapshot_id"] != snapshot
    assert audits(case) == before
