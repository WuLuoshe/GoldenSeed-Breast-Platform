"""Regression tests for report ambiguity, workflow persistence and runtime limits."""
import asyncio
import base64
import json
import os
import runpy
import sqlite3
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.exc import OperationalError

from test_breast_triage import _make_patient, system

BACKEND = Path(__file__).resolve().parents[1]


def test_report_fields():
    from app.breast_rules import build, extract
    for text in ("淋巴结转移情况：\n2/15", "淋巴结：第1组 2/15"):
        f = extract(text)
        assert (f["lymph_positive"], f["lymph_examined"]) == (2, 15)
    for text in ("报告日期:2026/12/26", "淋巴结：12/26/2026", "淋巴结：3/2", "淋巴结：1/100"):
        assert extract(text)["lymph_positive"] is None
    for label, extra in (("ER", "阳性"), ("PR", "阳性"), ("HER2", "3+")):
        f = build(f"{label}:{extra} ER:阴性 PR:阴性 HER2:0 Ki-67:19.5%")
        assert f[label.lower()] == f["molecular_subtype"] == "unknown"
        assert "复核" in f["subtype_reason"]
    f = extract("ＥＲ：陽性 ＰＲ：陰性 ER:阳性")
    assert (f["er"], f["pr"]) == ("positive", "negative")
    f = build("左乳 BI-RADS 0 右乳 BI-RADS 4C")
    assert f["birads"] is None and f["birads_conflict"] == ["0", "4C"]
    assert extract("BI-RADS 6 BI-RADS:6")["birads"] == "6"


@pytest.mark.parametrize("phrase,expected", [
    ("未见阳性", "not_amplified"), ("阴性", "not_amplified"), ("无扩增", "not_amplified"),
    ("未扩增", "not_amplified"), ("待查", "pending"), ("不确定", "pending"), ("阳性", "amplified")])
def test_fish(phrase, expected):
    from app.breast_rules import build
    f = build("ER:阴性 PR:阴性 HER2:2+ FISH" + phrase)
    assert f["her2_fish"] == expected
    assert (f["molecular_subtype"] == "her2_positive") == (expected == "amplified")


def test_0010_preflight(monkeypatch):
    from datetime import datetime
    migration = runpy.run_path(str(BACKEND / "migrations/versions/0010_followup_plan_breast_fields.py"))
    table = migration["workflow_event"]
    with create_engine("sqlite://").begin() as conn:
        table.create(conn)
        conn.execute(insert(table), dict(id=str(uuid4()), patient_id=str(uuid4()), author_id=str(uuid4()),
            role="clinician", kind="followup_plan", title="plan", created_at=datetime.now(),
            detail={"date": "0001-01-01T00:00:00+08:00"}))
        monkeypatch.setattr(migration["op"], "get_bind", lambda: conn)
        ddl = MagicMock()
        monkeypatch.setattr(migration["op"], "batch_alter_table", ddl)
        with pytest.raises(ValueError, match="Invalid UTC date"):
            migration["upgrade"]()
        ddl.assert_not_called()


def test_attachment_projection_and_download(system, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from app import breast_workflow as workflow
    client, actors = system
    pid = _make_patient(client, actors)
    headers = actors["clinician"]
    url = f"/v1/workflow/patients/{pid}"
    buf = BytesIO()
    Image.new("RGB", (16, 16)).save(buf, "PDF")
    binary = buf.getvalue()
    body = dict(kind="document", title="report", filename="private.pdf", mime="application/pdf",
                content=base64.b64encode(binary).decode())
    event = client.post(url + "/events", headers=headers, json=body).json()
    original = workflow.public_event

    def projected(row):
        assert "content" not in row["detail"]
        return original(row)

    monkeypatch.setattr(workflow, "public_event", projected)
    detail = client.get(url, headers=headers).json()["events"][0]["detail"]
    assert detail["size_bytes"] == len(binary)
    assert client.get(url + "/files/" + event["id"], headers=headers).content == binary
    with sqlite3.connect(Path(os.environ["RUNTIME_DIR"]) / "app.db") as db:
        actor, data = db.execute("SELECT actor_id, detail FROM audit_log WHERE target_id=? "
                                 "AND action='attachment_download'", (pid,)).fetchone()
        assert actor == event["author_id"] and json.loads(data) == {"event_id": event["id"]}


def test_batch_replay_and_recurrence_overflow(system):
    client, actors = system
    pid = _make_patient(client, actors)
    headers = actors["clinician"]
    assert client.put(f"/v1/patients/{pid}/breast-profile", headers=headers, json={
        "lesion_nature": "malignant", "management_stage": "stage2_malignant",
        "pcr_response": "pending"}).status_code == 200

    def send(body):
        return client.post(f"/v1/workflow/patients/{pid}/events", headers=headers, json=body)

    body = dict(kind="followup_plan", title="plan", date="9999-12-30T23:59:59-08:00",
                request_id=str(uuid4()), tasks=[dict(title="visit", frequency="daily")])
    assert send(body | {"date": "9999-12-31T23:59:59-08:00"}).status_code == 422
    first = send(body)
    assert first.status_code == 201, first.text
    assert send(body).json()["id"] == first.json()["id"]
    for change in (dict(pain=3), dict(filename="new"), dict(notes="new"), dict(date="2027-01-01"),
                   dict(tasks=[dict(title="visit", frequency="once")])):
        assert send(body | change).status_code == 409
    feedback = dict(kind="feedback", title="done", related_id=first.json()["id"])
    assert send(feedback).status_code == 422
    assert send(feedback).status_code == 422


def test_retired_followup_race(system, monkeypatch):
    from app import main
    from app.domain import Problem
    conn = MagicMock()
    conn.execute = AsyncMock(return_value=MagicMock())
    conn.execute.return_value.mappings.return_value.first.return_value = None
    engine = MagicMock()
    engine.begin.return_value.__aenter__.return_value = conn
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "one", AsyncMock(side_effect=[SimpleNamespace(patient_id="p"), None]))
    monkeypatch.setattr(main, "owned_patient", AsyncMock())
    with pytest.raises(Problem) as exc:
        asyncio.run(main.followup_complete(uuid4(), None))
    assert exc.value.status_code == 409


def test_health_timeout(system, monkeypatch):
    from app import main
    from app.domain import Problem
    engine = MagicMock()

    async def blocked(_):
        await asyncio.Event().wait()
    engine.connect.return_value.__aenter__.return_value.scalar = blocked
    monkeypatch.setattr(main, "engine", engine)
    timeout = asyncio.timeout

    def short(seconds):
        assert seconds == 2
        return timeout(0.01)

    monkeypatch.setattr(main, "asyncio", SimpleNamespace(timeout=short))
    with pytest.raises(Problem) as exc:
        asyncio.run(main.health())
    assert exc.value.status_code == 503


def test_health_slots(system):
    from app.http_guard import HTTPGuard, ACTIVE_REQUESTS, HEALTH_ACTIVE_REQUESTS

    async def run():
        gate = asyncio.Event()

        async def app(*args):
            await gate.wait()

        guard = HTTPGuard(app)
        guard.active = ACTIVE_REQUESTS
        send = AsyncMock()
        scope = dict(type="http", path="/health", method="GET")
        tasks = [asyncio.create_task(guard(scope, None, send)) for _ in range(HEALTH_ACTIVE_REQUESTS)]
        await asyncio.sleep(0)
        assert guard.health_active == 4
        await guard(scope | {"method": "HEAD"}, None, send)
        assert send.await_args_list[0].args[0]["status"] == 503
        gate.set()
        await asyncio.gather(*tasks)
        assert guard.health_active == 0 and guard.active == ACTIVE_REQUESTS

    asyncio.run(run())


@pytest.mark.parametrize("stop", [asyncio.CancelledError, KeyboardInterrupt])
def test_poll_retries_and_stops(system, monkeypatch, stop):
    from app import worker
    error = OperationalError("poll", {}, OSError())
    monkeypatch.setattr(worker, "due", AsyncMock(side_effect=[error] * 7 + [[], ["key"], stop()]))
    monkeypatch.setattr(worker, "execute", AsyncMock(side_effect=error))
    sleep = AsyncMock()
    monkeypatch.setattr(worker, "asyncio", SimpleNamespace(sleep=sleep))
    with pytest.raises(stop):
        asyncio.run(worker.local())
    assert [call.args[0] for call in sleep.await_args_list] == [1, 2, 4, 8, 16, 30, 30, .25, 1]


def test_ai_slide_scan_thread(system, monkeypatch):
    from app import wsi_routes
    current = threading.get_ident()

    def find(*args):
        assert threading.get_ident() != current
        return Path("a.tif")

    monkeypatch.setattr(wsi_routes, "engine", MagicMock())
    monkeypatch.setattr(wsi_routes, "owned_patient", AsyncMock())
    monkeypatch.setattr(wsi_routes, "find_slide", find)
    assert asyncio.run(wsi_routes.ai_slide(uuid4(), "CAMELYON", "a", None)) == "a"


def test_proxy_default():
    compose = (BACKEND.parent / "compose.yaml").read_text(encoding="utf8")
    assert "--forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-127.0.0.1}" in compose
    assert "--forwarded-allow-ips=*" not in compose
