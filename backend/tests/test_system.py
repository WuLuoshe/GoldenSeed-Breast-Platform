import asyncio
import json
import secrets
import sqlite3
from datetime import timedelta
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest


def require_test_database(tmp):
    # Alembic reads cached app.settings, not necessarily the current environment.
    from app import settings
    expected = "sqlite+aiosqlite:///" + (tmp / "app.db").as_posix()
    if settings.MIGRATION_DATABASE_URL != expected or settings.DATABASE_URL != expected:
        raise RuntimeError("Refusing migrations outside the fixture database")


@pytest.fixture(scope="module")
def system(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("breastcare")
    with pytest.MonkeyPatch.context() as env:
        passwords = {name: secrets.token_hex(24) for name in ("screener", "screener2", "admin", "clinician")}
        for name, password in passwords.items():
            env.setenv(f"{name.upper()}_PASSWORD", password)
        env.setenv("DATABASE_URL","sqlite+aiosqlite:///"+(tmp/"app.db").as_posix())
        env.setenv("MIGRATION_DATABASE_URL","sqlite+aiosqlite:///"+(tmp/"app.db").as_posix())
        env.setenv("OBJECT_MAP_KEY","aa"*32)
        env.setenv("RUNTIME_DIR",str(tmp))
        env.setenv("UPLOADS_PER_MIN","100")
        require_test_database(tmp)
        cfg = Config("alembic.ini")
        command.upgrade(cfg,"head")
        command.downgrade(cfg,"base")
        command.upgrade(cfg,"0002")
        legacy_id = str(uuid4())
        with sqlite3.connect(tmp / "app.db") as conn:
            conn.execute(
                "INSERT INTO audit_log (id, actor_id, action, target_type, target_id, timestamp, ip, detail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (legacy_id, "worker", "legacy_event", "case", legacy_id, "2025-01-01 00:00:00",
                 "192.0.2.10", "{}"),
            )
            conn.execute("INSERT INTO upload_quota VALUES (?, 1, 1)", (legacy_id,))
        command.upgrade(cfg, "0005")
        legacy_actor, legacy_patient, legacy_encounter, legacy_task = (str(uuid4()) for _ in range(4))
        legacy_key = "synthetic-legacy-retry-" + uuid4().hex
        created = "2025-01-01 00:00:00"
        with sqlite3.connect(tmp / "app.db") as conn:
            conn.execute("INSERT INTO patient VALUES (?, ?, 40, 'unknown', '{}', 1, ?)",
                         (legacy_patient, legacy_actor, created))
            conn.execute("INSERT INTO encounter (id, patient_id, screener_id, captured_at, status) "
                         "VALUES (?, ?, ?, ?, 'registered')", (legacy_encounter, legacy_patient, legacy_actor, created))
            conn.execute(
                "INSERT INTO ai_task (id, encounter_id, requested_by, idempotency_key, task_type, input_ref, "
                "request_hash, status, retry_count, attempt, available_at, created_at) "
                "VALUES (?, ?, ?, ?, 'triage_support', '{}', ?, 'cancelled', 0, 0, ?, ?)",
                (legacy_task, legacy_encounter, legacy_actor, legacy_key, "0" * 64, created, created),
            )
        command.upgrade(cfg,"0009")
        old_plan, old_feedback, old_review = (str(uuid4()) for _ in range(3))
        with sqlite3.connect(tmp / "app.db") as conn:
            conn.executemany(
                "INSERT INTO breast_workflow_event (id, patient_id, author_id, role, kind, title, detail, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    (old_plan, legacy_patient, legacy_actor, "clinician", "followup_plan", "Old plan",
                     json.dumps({"date": "2026-12-20T18:00:00+08:00", "notes": "Old workflow plan"}), created),
                    (old_feedback, legacy_patient, legacy_actor, "patient", "feedback", "Old feedback",
                     json.dumps({"related_id": old_plan}), created),
                    (old_review, legacy_patient, legacy_actor, "clinician", "task_complete", "Old review",
                     json.dumps({"related_id": old_feedback}), created),
                ),
            )
        command.upgrade(cfg,"head")
        from app.idempotency import fingerprint
        with sqlite3.connect(tmp / "app.db") as conn:
            assert "ip" not in {column[1] for column in conn.execute("PRAGMA table_info(audit_log)")}
            assert conn.execute("SELECT action FROM audit_log WHERE id = ?", (legacy_id,)).fetchone() == (
                "legacy_event",
            )
            assert conn.execute("SELECT count(*) FROM upload_quota").fetchone() == (0,)
            assert conn.execute("SELECT idempotency_key FROM ai_task WHERE id = ?", (legacy_task,)).fetchone() == (
                fingerprint(legacy_actor, legacy_key),
            )
            migrated_plan = conn.execute(
                "SELECT scheduled_at, status, lesion_nature, recurrence_risk_level, summary FROM followup_plan WHERE id = ?",
                (old_plan,),
            ).fetchone()
            assert migrated_plan == ("2026-12-20 10:00:00.000000", "completed", "pending", "unknown", "Old workflow plan")
        from app.main import app
        with TestClient(app) as client:
            assert client.get("/health").json() == {"status": "ok"}
            actors = {}
            for name in ("screener","screener2","admin","clinician"):
                res = client.post("/v1/auth/token", json={"username":name,"password":passwords[name]})
                assert res.status_code == 200, res.text
                actors[name] = {"Authorization":"Bearer "+res.json()["access_token"]}
            yield client,actors

def headers(actors,who="screener",**kw):
    return actors[who] | kw

def post(client,actors,route,data,who="screener",status=201,**kw):
    r = client.post("/v1/"+route,json=data,headers=headers(actors,who,**kw))
    assert r.status_code==status,r.text
    return r.json()

def visit(client,actors):
    p = post(client,actors,"patients",{"age":45,"sex":"unknown"})
    e = post(client,actors,"encounters",{"patient_id":p["id"]})
    return p["id"],e["id"]

def upload(client,actors,eid,*,key=None,source="synthetic",consent=None,mode="normal",status=202,site=None):
    from app.fixtures import png
    url = f"/v1/encounters/{eid}/images?source={source}"
    if consent:
        url += f"&consent_id={consent}"
    if site:
        url += f"&anatomical_site={site}"
    res = client.post(url,content=png(mode),headers=headers(actors,**{
        "Content-Type":"image/png","Idempotency-Key":key or uuid4().hex}))
    assert res.status_code==status,res.text
    return res.json()

def job(client,actors,tid):
    return client.get("/v1/tasks/"+tid,headers=actors["screener"]).json()


def test_login_limits_use_keyed_client_identifiers(system, monkeypatch):
    from app import auth
    from app.main import app

    fixed_time = auth.now()
    monkeypatch.setattr(auth, "now", lambda: fixed_time)
    first, second = "192.0.2.20", "192.0.2.21"
    minute = int(fixed_time.timestamp() // 60)
    assert auth.login_rate_key(first, minute) != auth.account_id("ip:" + first)
    assert auth.login_rate_key(first, minute) != auth.login_rate_key(second, minute)
    assert auth.login_rate_key(first, minute) != auth.login_rate_key(first, minute + 1)
    credentials = {"username": "screener", "password": "invalid"}
    with TestClient(app, client=(first, 1234)) as client:
        for _ in range(20):
            assert client.post("/v1/auth/token", json=credentials).status_code == 401
        assert client.post("/v1/auth/token", json=credentials).status_code == 429
    with TestClient(app, client=(second, 1234)) as client:
        assert client.post("/v1/auth/token", json=credentials).status_code == 401
        monkeypatch.setattr(auth, "now", lambda: fixed_time + timedelta(minutes=2))
        assert client.post("/v1/auth/token", json=credentials).status_code == 401
    with sqlite3.connect(auth.engine.url.database) as db:
        assert db.execute("SELECT COUNT(*) FROM upload_quota WHERE minute <= ?", (minute,)).fetchone() == (0,)

def test_rbac_and_owner(system):
    c,a = system
    pid,eid = visit(c,a)
    route = f"/v1/patients/{pid}/timeline"
    assert c.get(route).status_code == 401
    assert c.get(route,headers=a["screener2"]).status_code == 404
    assert c.get(route,headers=a["clinician"]).status_code == 200
    assert c.get("/v1/audit",headers=a["clinician"]).status_code == 403
    assert c.post("/v1/patients",json={"age":40,"sex":"unknown"},headers=a["clinician"]).status_code == 403
    assert c.post("/v1/patients",json={"age":40,"sex":"unknown","is_simulated":False},headers=a["screener"]).status_code == 422


def test_private_metadata_and_uniform_not_found(system):
    from app import auth
    from app.idempotency import fingerprint
    from app.tasks import execute

    client, actors = system
    patient, encounter = visit(client, actors)
    retry_key = "synthetic-external-reference-" + uuid4().hex
    result = upload(client, actors, encounter, key=retry_key)
    assert upload(client, actors, encounter, key=retry_key) == result
    with sqlite3.connect(auth.engine.url.database) as db:
        stored = db.execute("SELECT idempotency_key FROM ai_task WHERE id = ?", (result["task_id"],)).fetchone()[0]
    assert stored == fingerprint(auth.account_id("screener"), retry_key)
    assert stored != fingerprint(auth.account_id("screener2"), retry_key)
    for prefix, object_id, suffix in (
        ("images", result["image_id"], ""),
        ("images", result["image_id"], "/content"),
        ("images", result["image_id"], "/annotations"),
        ("tasks", result["task_id"], ""),
    ):
        foreign = client.get(f"/v1/{prefix}/{object_id}{suffix}", headers=actors["screener2"])
        absent = client.get(f"/v1/{prefix}/{uuid4()}{suffix}", headers=actors["screener2"])
        assert foreign.status_code == absent.status_code == 404
        assert foreign.json() == absent.json()
    assert client.get("/openapi.json").status_code == 401
    assert client.get("/openapi.json", headers=actors["clinician"]).status_code == 403
    schema = client.get("/openapi.json", headers=actors["admin"])
    assert schema.status_code == 200
    assert schema.headers["cache-control"] == "no-store"
    assert "/v1/auth/token" in schema.json()["paths"]
    export = client.get(f"/v1/patients/{patient}/export", headers=actors["admin"])
    assert export.status_code == 200
    assert export.headers["content-disposition"] == 'attachment; filename="breastcare-timeline.json"'
    assert export.json()["patient"]["id"] == patient
    asyncio.run(execute(result["task_id"]))


def test_staff_credentials_and_private_errors(system, monkeypatch, caplog):
    import jwt
    from app import auth, main

    client, actors = system
    credentials = {"username": "admin", "password": auth.STAFF_PASSWORDS["screener"]}
    assert client.post("/v1/auth/token", json=credentials).status_code == 401
    claims = jwt.decode(actors["admin"]["Authorization"].split()[1], options={"verify_signature": False})
    del claims["staff_version"]
    legacy = jwt.encode(claims, auth.cfg.JWT_SECRET, algorithm="HS256")
    assert client.get("/v1/audit", headers={"Authorization": f"Bearer {legacy}"}).status_code == 401
    assert client.get("/v1/audit", headers=actors["admin"]).headers["cache-control"] == "no-store"

    async def failing_login(*args):
        raise RuntimeError("synthetic-private-marker")

    monkeypatch.setattr(main, "login", failing_login)
    response = client.post("/v1/auth/token", json=credentials)
    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert "synthetic-private-marker" not in response.text + caplog.text
    assert client.post("/v1/auth/token", json=credentials | {"password": "sample\x00"}).status_code == 422


def test_http_body_limit_before_model_validation(system, monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app import http_guard, main

    monkeypatch.setattr(http_guard, "JSON_MAX_BYTES", 512)

    async def check():
        async with AsyncClient(transport=ASGITransport(app=main.app), base_url="http://test") as client:
            delivered = 0

            async def body():
                nonlocal delivered
                for _ in range(10):
                    delivered += 1
                    yield b" " * 256

            response = await client.post("/v1/auth/token", content=body())
            assert response.status_code == 413
            assert response.json()["detail"]["code"] == "BODY_TOO_LARGE"
            assert delivered == 3
            response = await client.post("/v1/auth/token", content=b" " * 1024 + b"{}",
                                         headers={"Content-Type": "application/json"})
            assert response.status_code == 413
            monkeypatch.setattr(http_guard, "BODY_TIMEOUT", 0.01)

            async def slow_body():
                await asyncio.sleep(0.2)
                yield b"{}"

            response = await client.post("/v1/auth/token", content=slow_body())
            assert response.status_code == 408

    asyncio.run(check())


def test_queue_cap_preserves_idempotent_retries(system, monkeypatch):
    from app import settings
    from app import tasks

    client, actors = system
    _, eid = visit(client, actors)
    key = uuid4().hex
    first = upload(client, actors, eid, key=key)
    monkeypatch.setattr(settings, "TASKS_PER_ACCOUNT", 1)
    assert upload(client, actors, eid, key=key) == first
    assert upload(client, actors, eid, status=429)["detail"]["code"] == "TASK_QUEUE_FULL"
    asyncio.run(tasks.execute(first["task_id"]))
    second = upload(client, actors, eid)["task_id"]
    dispatch_time = tasks.now()
    monkeypatch.setattr(tasks, "now", lambda: dispatch_time)
    assert second in asyncio.run(tasks.due(reserve_delivery=True))
    assert second not in asyncio.run(tasks.due(reserve_delivery=True))
    monkeypatch.setattr(tasks, "now", lambda: dispatch_time + timedelta(seconds=tasks.DELIVERY_WINDOW_SECONDS))
    assert second in asyncio.run(tasks.due(reserve_delivery=True))

def test_tasks_duplicate_delivery_and_cancel(system):
    from app.tasks import claim, complete, execute
    c,a = system
    _,eid = visit(c,a)
    key = uuid4().hex
    result = upload(c,a,eid,key=key)
    assert upload(c,a,eid,key=key)==result
    assert upload(c,a,eid,key=key,mode="dark",status=409)["detail"]["code"]=="IDEMPOTENCY_CONFLICT"
    tid = result["task_id"]
    assert job(c,a,tid)["status"]=="pending"
    async def run():
        await asyncio.gather(execute(tid),execute(tid))
    asyncio.run(run())
    assert job(c,a,tid)["status"]=="succeeded"
    audit = c.get(f"/v1/audit?target_id={tid}",headers=a["admin"]).json()
    assert sum(r["action"]=="task_started" for r in audit)==1
    assert sum(r["action"]=="ai_inference" for r in audit)==1
    other = upload(c,a,eid)["task_id"]
    leased = asyncio.run(claim(other))
    assert job(c,a,other)["status"]=="running"
    assert post(c,a,f"tasks/{other}/cancel",None,status=200)["status"]=="cancelled"
    asyncio.run(complete(leased,{},None,None,"stale-worker"))
    assert job(c,a,other)["status"]=="cancelled"

@pytest.mark.parametrize("phase", ["submit", "get_result"])
def test_provider_wait_allows_cancel_and_discards_late_result(system, monkeypatch, phase):
    from app import tasks
    from app.providers import LocalStub
    c, a = system
    _, eid = visit(c, a)
    tid = upload(c, a, eid)["task_id"]
    provider = LocalStub()
    original = getattr(provider, phase)

    async def run():
        waiting, release = asyncio.Event(), asyncio.Event()
        async def pause(value):
            waiting.set()
            await release.wait()
            return await original(value)
        monkeypatch.setattr(provider, phase, pause)
        monkeypatch.setattr(tasks, "provider", lambda: provider)
        worker = asyncio.create_task(tasks.execute(tid))
        try:
            await asyncio.wait_for(waiting.wait(), 3)
            cancelled = await asyncio.to_thread(post, c, a, f"tasks/{tid}/cancel", None, status=200)
            assert cancelled["status"] == "cancelled"
        finally:
            release.set()
            await worker
    asyncio.run(run())
    assert job(c, a, tid)["status"] == "cancelled"
    audit = c.get(f"/v1/audit?target_id={tid}", headers=a["admin"]).json()
    assert not any(event["action"] == "ai_inference" for event in audit)


def test_consent_revoked_during_inference_prevents_result_write(system, monkeypatch):
    from app import tasks
    from app.providers import LocalStub
    c, a = system
    pid, eid = visit(c, a)
    cid = post(c, a, f"patients/{pid}/image-consents", {"evidence_ref": str(uuid4())})["id"]
    tid = upload(c, a, eid, consent=cid)["task_id"]
    provider = LocalStub()
    original = provider.get_result
    async def revoke_then_return(handle):
        result = await original(handle)
        await asyncio.to_thread(post, c, a, f"patients/{pid}/image-consents/{cid}/revoke", None, status=200)
        return result
    monkeypatch.setattr(provider, "get_result", revoke_then_return)
    monkeypatch.setattr(tasks, "provider", lambda: provider)
    asyncio.run(tasks.execute(tid))
    result = job(c, a, tid)
    assert (result["status"], result["error_code"]) == ("failed", "CONSENT_REQUIRED")
    assert not result.get("result")


def test_reclaimed_task_rejects_stale_success_and_failure(system, monkeypatch):
    from sqlalchemy import update
    from app import tasks, settings
    from app.db import engine, now
    from app.schema_v5 import task
    c, a = system
    _, eid = visit(c, a)
    tid = upload(c, a, eid)["task_id"]
    monkeypatch.setattr(settings, "RETRY_DELAY", 0)

    async def run():
        stale = await tasks.claim(tid)
        async with engine.begin() as conn:
            await conn.execute(update(task).where(task.c.id == tid).values(lease_until=now()-timedelta(seconds=1)))
        await tasks.due()
        current = await tasks.claim(tid)
        assert current.attempt == stale.attempt + 1
        await tasks.complete(stale, {}, None, None, "stale")
        async with engine.begin() as conn:
            await tasks.failure_callback(conn, stale, "STALE", "Late failure", False)
        await tasks.complete(current, *await tasks.calculate(current))
    asyncio.run(run())
    assert job(c, a, tid)["status"] == "succeeded"


def test_provider_failure_is_recorded(system, monkeypatch):
    from app import tasks, settings
    from app.providers import LocalStub
    c, a = system
    _, eid = visit(c, a)
    tid = upload(c, a, eid)["task_id"]
    async def fail_result(self, handle):
        raise RuntimeError("provider failed")
    monkeypatch.setattr(LocalStub, "get_result", fail_result)
    monkeypatch.setattr(settings, "MAX_RETRIES", 0)
    asyncio.run(tasks.execute(tid))
    result = job(c, a, tid)
    assert (result["status"], result["error_code"]) == ("failed", "INFERENCE_FAILED")


def test_timeout_retries_and_expired_lease(system, monkeypatch):
    from app import tasks,settings
    from app.db import engine, now
    from app.schema_v1 import ai_task
    from sqlalchemy import update
    c,a=system
    _,eid=visit(c,a)
    tid=upload(c,a,eid)["task_id"]
    monkeypatch.setattr(settings,"MAX_RETRIES",1)
    monkeypatch.setattr(settings,"TASK_TIMEOUT",.05)
    async def hang(_):
        await asyncio.sleep(1)
    monkeypatch.setattr(tasks,"calculate",hang)
    async def make_due(**kw):
        async with engine.begin() as conn:
            await conn.execute(update(ai_task).where(ai_task.c.id==tid).values(**kw))
    asyncio.run(tasks.execute(tid))
    assert job(c,a,tid)["status"]=="pending"
    assert job(c,a,tid)["retry_count"]==1
    asyncio.run(make_due(available_at=now()-timedelta(seconds=1)))
    asyncio.run(tasks.claim(tid))
    asyncio.run(make_due(lease_until=now()-timedelta(seconds=1)))
    asyncio.run(tasks.due())
    assert job(c,a,tid)["error_code"]=="LEASE_EXPIRED"
    assert job(c,a,tid)["status"]=="failed"

def test_consent_and_limits(system, monkeypatch):
    from hashlib import sha256
    from app import settings
    from app.fixtures import png
    from app.tasks import execute
    c,a=system
    pid,eid=visit(c,a)
    cid=post(c,a,f"patients/{pid}/image-consents",{"evidence_ref":str(uuid4())})["id"]
    result=upload(c,a,eid,consent=cid)
    post(c,a,f"patients/{pid}/image-consents/{cid}/revoke",None,status=200)
    asyncio.run(execute(result["task_id"]))
    assert job(c,a,result["task_id"])["error_code"]=="CONSENT_REQUIRED"
    assert upload(c,a,eid,source="public",status=403)["detail"]["code"]=="IMAGE_NOT_APPROVED"
    monkeypatch.setattr(settings, "PUBLIC_DIGESTS", {sha256(png("normal")).hexdigest()})
    assert upload(c,a,eid,source="public",status=409)["detail"]["code"] == "CONSENT_REQUIRED"
    assert upload(c,a,eid,source="public",consent=cid,status=409)["detail"]["code"] == "CONSENT_REQUIRED"
    approved = post(c,a,f"patients/{pid}/image-consents",{"evidence_ref":str(uuid4())})["id"]
    public_image = upload(c,a,eid,source="public",consent=approved)
    asyncio.run(execute(public_image["task_id"]))
    assert job(c,a,public_image["task_id"])["status"] == "succeeded"
    audit = c.get(f"/v1/audit?target_id={public_image['task_id']}",headers=a["admin"]).json()
    inference = next(event for event in audit if event["action"] == "ai_inference")
    assert "ip" not in inference
    assert inference["detail"]["image_inputs"] == [{"image_id":public_image["image_id"],"consent_id":approved}]
    with monkeypatch.context() as m:
        m.setattr(settings,"MAX_BYTES",64)
        assert upload(c,a,eid,status=413)["detail"]["code"]=="IMAGE_TOO_LARGE"
    with monkeypatch.context() as m:
        m.setattr(settings,"UPLOADS_PER_MIN",1)
        assert upload(c,a,eid,status=429)["detail"]["code"]=="RATE_LIMITED"

def test_rules_boolean_semantics_and_validation(system):
    from app.rules import evaluate
    c,a=system
    version=uuid4().hex
    rules=[{"name":"conjunction","when":{"all":[{"history":"smoking"},
        {"not":{"any":[{"symptom":"pain"},{"image_risk":"high"}]}}]},"level":"priority"},
        {"name":"fallback","when":None,"level":"routine"}]
    row=post(c,a,"rulesets",{"version":version,"rules":rules},who="admin")
    assert evaluate(row["rules"],{"history":["smoking"],"symptom":[],"image_risk":["low"]})==("priority","conjunction")
    assert evaluate(row["rules"],{"history":["smoking"],"symptom":["pain"],"image_risk":["low"]})==("routine","fallback")
    assert post(c,a,"rulesets",{"version":version,"rules":rules},who="admin",status=409)["detail"]["code"]=="VERSION_EXISTS"
    rules[0]["when"]={"exec":"unsafe"}
    assert post(c,a,"rulesets",{"version":uuid4().hex,"rules":rules},who="admin",status=422)["detail"]["code"]=="INVALID_RULESET"

def test_questionnaire_version_and_answer_types(system):
    c,a = system
    _,eid = visit(c,a)
    version = uuid4().hex
    post(c,a,"questionnaire-templates",{"version":version,"name":"sample","items":[
        {"linkId":"bleeding","type":"boolean"},
        {"linkId":"duration","type":"number"},
        {"linkId":"sites","type":"multiple","options":["tongue","other"]}]},who="admin")
    route = f"encounters/{eid}/questionnaire-responses"
    data = {"template_version":version,"answers":{"bleeding":1,"duration":4,"sites":["tongue"]}}
    assert post(c,a,route,data,status=422)["detail"]["code"]=="INVALID_ANSWERS"
    data["answers"]["bleeding"] = True
    assert post(c,a,route,data)["answers"] == data["answers"]
    assert post(c,a,route,data,status=409)["detail"]["code"]=="RESPONSE_EXISTS"

def test_audit_is_append_only_and_failure_rolls_back(system,monkeypatch,caplog):
    from sqlalchemy import func, select, update
    from sqlalchemy.exc import DatabaseError
    from app.db import engine
    from app.schema_v1 import patient
    from app.schema_v3 import audit_log
    import app.main as main
    c,a = system
    async def count():
        async with engine.connect() as conn:
            return await conn.scalar(select(func.count()).select_from(patient))
    async def overwrite():
        async with engine.begin() as conn:
            await conn.execute(update(audit_log).values(action="overwrite"))
    with pytest.raises(DatabaseError,match="append-only"):
        asyncio.run(overwrite())
    previous=asyncio.run(count())
    private = "synthetic private questionnaire answer"
    async def broken(*args,**kwargs):
        try:
            raise ValueError(private)
        except ValueError as exc:
            raise RuntimeError("test audit write failure") from exc
    monkeypatch.setattr(main,"record",broken)
    response = c.post("/v1/patients",json={"age":19,"sex":"unknown"},headers=a["screener"])
    assert response.status_code == 500
    assert response.json() == {"detail": {
        "code": "INTERNAL_ERROR", "message": "Operation could not be completed",
    }}
    assert "INTERNAL_ERROR (RuntimeError)" in caplog.text
    assert private not in caplog.text
    assert "test audit write failure" not in caplog.text
    assert asyncio.run(count())==previous


def test_storage_failure_keeps_object_path_private(system, monkeypatch, caplog):
    from app.storage import Filesystem

    client, actors = system
    _, encounter_id = visit(client, actors)
    image_id = upload(client, actors, encounter_id)["image_id"]
    route = f"/v1/images/{image_id}/content"
    auth = actors["screener"]
    assert client.get(route, headers=auth).status_code == 200

    private = "/synthetic/private/object"
    async def missing(self, lane, key):
        raise FileNotFoundError(2, "No such file", private)

    monkeypatch.setattr(Filesystem, "get", missing)
    response = client.get(route, headers=auth)
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "INTERNAL_ERROR"
    assert "INTERNAL_ERROR (FileNotFoundError)" in caplog.text
    assert private not in caplog.text


def test_postgres_json_rejects_invalid_values_before_binding(system):
    import json
    from app.db import _postgres_json_dumps

    valid = {"answers": {"note": ["普通文本", "literal \\u0000"]}}
    assert json.loads(_postgres_json_dumps(valid)) == valid
    for invalid in (
        {"answers": {"note": "private\x00text"}},
        {"answers": [{"private\x00key": "answer"}]},
        {"answers": {"note": "private\ud800text"}},
        {"answers": {"number": float("nan")}},
    ):
        with pytest.raises(ValueError) as error:
            _postgres_json_dumps(invalid)
        assert "private" not in str(error.value)


def test_patient_portal_ownership_and_revocation(system):
    client, actors = system
    patient, visit_id = visit(client, actors)
    other, other_visit = visit(client, actors)
    own_image = upload(client, actors, visit_id)["image_id"]
    other_image = upload(client, actors, other_visit)["image_id"]
    account_path = f"patients/{patient}/portal-account"
    data = {"password": "Synthetic-test-password-123"}
    post(client, actors, account_path, data, who="clinician", status=403)
    account = post(client, actors, account_path, data, who="admin")
    assert "password" not in account
    login_response = client.post("/v1/auth/token", json={"username": account["username"], **data})
    assert login_response.status_code == 200
    portal = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
    assert client.get("/v1/patients/me", headers=portal).json()["id"] == patient
    assert client.get(f"/v1/images/{own_image}/content", headers=portal).status_code == 200
    assert client.get(f"/v1/images/{other_image}/content", headers=portal).status_code == 404
    assert client.get(f"/v1/patients/{other}/timeline", headers=portal).status_code == 403
    assert client.get("/v1/patients", headers=portal).status_code == 403
    assert client.get("/v1/screenings", headers=portal).status_code == 403
    assert client.get(f"/v1/screenings/{visit_id}", headers=portal).status_code == 403
    assert client.get(f"/v1/followups?patient_id={patient}", headers=portal).status_code == 403
    assert client.get(f"/v1/{account_path}", headers=portal).status_code == 405
    assert client.delete(f"/v1/{account_path}", headers=actors["admin"]).status_code == 204
    assert client.get("/v1/patients/me", headers=portal).status_code == 401


def test_workspace_pagination_and_ownership(system, monkeypatch):
    from app import main, v1_routes
    from app.db import now
    from app.tasks import execute

    client, actors = system
    timestamp = now()
    monkeypatch.setattr(main, "now", lambda: timestamp)
    pid, eid = visit(client, actors)
    second = post(client, actors, "encounters", {"patient_id": pid})["id"]
    foreign = post(client, actors, "patients", {"age": 47, "sex": "unknown"}, who="screener2")["id"]
    foreign_visit = post(client, actors, "encounters", {"patient_id": foreign}, who="screener2")["id"]

    def get(path, who="screener", expected_status=200, **params):
        response = client.get(f"/v1/{path}", headers=actors[who], params=params)
        assert response.status_code == expected_status, response.text
        assert response.headers["cache-control"] == "no-store"
        return response.json()

    assert client.get("/v1/patients").status_code == 401
    assert foreign not in {row["id"] for row in get("patients", limit=100)["items"]}
    assert foreign in {row["id"] for row in get("patients", "clinician", limit=100)["items"]}
    patient_page = get("patients", "clinician", limit=1)
    next_page = get("patients", "clinician", limit=1, cursor=patient_page["next_cursor"])
    assert next_page["items"][0]["id"] != patient_page["items"][0]["id"]
    assert set(patient_page["items"][0]) == {"id", "age", "sex", "lesion_nature", "management_stage", "created_at"}
    get("patients", expected_status=422, limit=101)
    get("patients", expected_status=422, cursor="invalid")

    filters = {"patient_id": pid, "status": "registered", "review_status": "pending"}
    first_page = get("screenings", limit=1, **filters)
    last_page = get("screenings", limit=1, cursor=first_page["next_cursor"], **filters)
    assert [row["id"] for page in (first_page, last_page) for row in page["items"]] == sorted(
        [eid, second], reverse=True)
    assert last_page["next_cursor"] is None
    assert get("screenings", patient_id=foreign)["items"] == []
    assert get(f"screenings/{foreign_visit}", expected_status=404) == get(
        f"screenings/{uuid4()}", expected_status=404)

    uploaded = upload(client, actors, eid)
    other_image = upload(client, actors, eid)
    for item in (uploaded, other_image):
        asyncio.run(execute(item["task_id"]))
    review_path = f"tasks/{uploaded['task_id']}/reviews"
    # Freeze the review clock too, and force UUID order to oppose write order.
    monkeypatch.setattr(v1_routes, "now", lambda: timestamp)
    review_ids = iter(["ffffffff-ffff-4fff-bfff-ffffffffffff", "00000000-0000-4000-8000-000000000001"])
    monkeypatch.setattr(v1_routes, "uid", lambda: next(review_ids))
    post(client, actors, review_path, {"decision": "rejected", "notes": "Synthetic first review"}, who="clinician")
    post(client, actors, review_path, {"decision": "approved", "notes": "Synthetic second review"}, who="clinician")
    history = get(review_path, who="clinician")
    assert history["status"] == "approved"
    assert [r["decision"] for r in history["reviews"]] == ["approved", "rejected"]
    detail = get(f"screenings/{eid}", limit=1)
    next_images = get(f"screenings/{eid}", limit=1, cursor=detail["images"]["next_cursor"])["images"]
    assert {detail["images"]["items"][0]["id"], next_images["items"][0]["id"]} == {
        uploaded["image_id"], other_image["image_id"]}
    assert "storage_key" not in detail["images"]["items"][0]
    assert detail["review_status"] == "approved"
    assert "notes" not in detail and "screener_id" not in detail
    reviewed = get("screenings", patient_id=pid, review_status="approved")
    assert [row["id"] for row in reviewed["items"]] == [eid]
    assert get("followups", patient_id=foreign) == get("followups", patient_id=str(uuid4()))


def test_lesion_history_and_clinician_correction(system):
    from app.tasks import execute

    client, actors = system
    pid, eid = visit(client, actors)
    later = post(client, actors, "encounters", {"patient_id": pid})["id"]
    _, unrelated = visit(client, actors)
    body = {"first_encounter_id": eid, "anatomical_site": "DEMO_TONGUE"}
    post(client, actors, f"patients/{pid}/lesions",
         body | {"first_encounter_id": unrelated}, who="clinician", status=409)
    lesion = post(client, actors, f"patients/{pid}/lesions", body, who="clinician")
    route = f"lesions/{lesion['id']}/observations"
    observations = []
    linked_images = []
    for visit_id in (eid, later, unrelated):
        uploaded = upload(client, actors, visit_id, site="DEMO_TONGUE")
        ann = post(client, actors, f"images/{uploaded['image_id']}/annotations",
                   {"coordinates": [[0.1, 0.1], [0.1, 0.4], [0.4, 0.4]], "kind": "uncertain"},
                   who="clinician")
        link = post(client, actors, route, {"annotation_id": ann["id"]}, who="clinician",
                    status=409 if visit_id == unrelated else 201)
        if visit_id != unrelated:
            observations.append(link)
            linked_images.append(uploaded["image_id"])
            asyncio.run(execute(uploaded["task_id"]))
    assert client.get(f"/v1/lesions/{lesion['id']}", headers=actors["clinician"]).json()["observations"] == observations
    assert client.get(f"/v1/patients/{pid}/lesions", headers=actors["clinician"]).json()[0]["id"] == lesion["id"]
    pair = {"baseline_image_id": linked_images[0], "followup_image_id": linked_images[1]}
    post(client, actors, "tasks/longitudinal-compare", pair | {"lesion_id": str(uuid4())},
         who="clinician", status=409, **{"Idempotency-Key": str(uuid4())})
    comparison = post(client, actors, "tasks/longitudinal-compare", pair | {"lesion_id": lesion["id"]},
                      who="clinician", status=202, **{"Idempotency-Key": str(uuid4())})
    asyncio.run(execute(comparison["task_id"]))
    assert job(client, actors, comparison["task_id"])["status"] == "succeeded"
    tid = uploaded["task_id"]
    review_path = f"tasks/{tid}/reviews"
    review = {"decision": "approved", "notes": "Synthetic clinical review"}
    post(client, actors, review_path, review, status=403)
    post(client, actors, review_path, review, who="clinician", status=409)
    asyncio.run(execute(tid))
    original = job(client, actors, tid)["result"]
    assert client.get(f"/v1/{review_path}", headers=actors["clinician"]).json()["status"] == "pending"
    corrected = original | {"sharpness": 0.55}
    post(client, actors, review_path, {"decision": "corrected", "notes": "Synthetic correction",
                                      "corrected_result": corrected | {"simulated": False}},
         who="clinician", status=422)
    post(client, actors, review_path, {"decision": "corrected", "notes": "Synthetic correction",
                                      "corrected_result": corrected}, who="clinician")
    history = client.get(f"/v1/{review_path}", headers=actors["clinician"]).json()
    assert history["status"] == "corrected" and history["reviews"][0]["corrected_result"] == corrected
    assert job(client, actors, tid)["result"] == original


def test_ct_consent_geometry_views_and_marker_roundtrip(system, monkeypatch):
    import hashlib
    import io
    import struct

    import numpy as np
    from app import settings
    from scripts.ct_sample import synthetic_archive

    client, actors = system
    pid, eid = visit(client, actors)
    cid = post(client, actors, f"patients/{pid}/image-consents", {"evidence_ref": str(uuid4())})["id"]
    route = f"/v1/encounters/{eid}/ct-studies?consent_id={cid}"
    lesion = post(client, actors, f"patients/{pid}/lesions",
                  {"first_encounter_id": eid, "anatomical_site": "DEMO_CT"}, who="clinician")
    payload = synthetic_archive()
    invalid = [synthetic_archive((0, 2, 5)), synthetic_archive(identifying=True),
               synthetic_archive(shifted=True), b"Not a ZIP"]
    ct_headers = headers(actors, "clinician", **{"Content-Type": "application/zip"})
    assert client.post(route, content=payload, headers=ct_headers).status_code == 403
    monkeypatch.setattr(settings, "CT_DIGESTS", {hashlib.sha256(item).hexdigest() for item in [payload, *invalid]})
    assert client.post(route, content=payload, headers=headers(actors)).status_code == 403
    for bad in invalid:
        result = client.post(route, content=bad, headers=ct_headers)
        assert result.status_code == 422, result.text
        assert result.json()["detail"]["code"] == "INVALID_DICOM"
    response = client.post(route, content=payload, headers=ct_headers)
    assert response.status_code == 201, response.text
    study = response.json()
    assert client.post(route, content=payload, headers=ct_headers).json() == study
    assert study["geometry"]["shape_zyx"] == [3, 24, 32]
    assert study["geometry"]["spacing_xyz_mm"] == [0.5, 0.8, 2.0]
    assert "storage_key" not in study
    assert "archive_sha256" not in study
    listing = client.get(route.split("?")[0], headers=actors["clinician"])
    assert listing.json() == [study]
    base = f"ct-studies/{study['id']}"
    volume = client.get(f"/v1/{base}/volume", headers=actors["clinician"])
    assert volume.status_code == 200
    assert np.load(io.BytesIO(volume.content), allow_pickle=False)[:, 0, 0].tolist() == [-24, -4, 16]
    for plane, dims in (("axial", (32, 24)), ("coronal", (32, 3)), ("sagittal", (24, 3))):
        png = client.get(f"/v1/{base}/slices/{plane}?index=1", headers=actors["clinician"])
        assert png.status_code == 200 and png.headers["content-type"] == "image/png"
        assert struct.unpack("!II", png.content[16:24]) == dims
    assert client.get(f"/v1/{base}/slices/axial?index=3", headers=actors["clinician"]).status_code == 422
    marker = {"label_code": "DEMO_POINT", "lesion_id": lesion["id"]}
    created = post(client, actors, f"{base}/markers",
                   marker | {"space": "voxel_xyz", "position": [2, 3, 1]}, who="clinician")
    assert created["lps_mm"] == pytest.approx([7.6, 21, 32])
    reversed_point = post(client, actors, f"{base}/markers",
                          marker | {"space": "lps_mm", "position": [7.6, 21, 32]}, who="clinician")
    assert reversed_point["voxel_xyz"] == pytest.approx([2, 3, 1])
    post(client, actors, f"{base}/markers",
         marker | {"space": "voxel_xyz", "position": [99, 0, 0]}, who="clinician", status=422)
    assert len(client.get(f"/v1/{base}/markers", headers=actors["clinician"]).json()) == 2
    post(client, actors, f"patients/{pid}/image-consents/{cid}/revoke", None, status=200)
    assert client.post(route, content=payload, headers=ct_headers).status_code == 409
    assert client.get(f"/v1/{base}/volume", headers=actors["clinician"]).status_code == 409
    assert client.get(route.split("?")[0], headers=actors["clinician"]).json() == []


def test_birads_follows_signed_profile_and_can_be_cleared(system):
    client, actors = system
    pid, _ = visit(client, actors)
    path = f"/v1/patients/{pid}/breast-profile"
    headers = actors["clinician"]
    assert client.get(path, headers=headers).json()["birads"] is None
    payload = {"lesion_nature": "benign", "management_stage": "stage2_benign", "birads": "4A"}
    saved = client.put(path, json=payload, headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["birads"] == "4A"
    assert client.put(path, json={"birads": "bad"}, headers=headers).status_code == 422
    assert client.put(path, json={"birads": "3"}, headers=actors["screener"]).status_code == 403
    assert client.get(path, headers=headers).json()["birads"] == "4A"
    advanced = client.put(path, json={"lesion_nature": "benign", "management_stage": "stage3_followup"},
                          headers=headers)
    assert advanced.json()["birads"] == "4A"
    post(client, actors, f"workflow/patients/{pid}/events", {"kind": "review", "title": "其他复评"}, who="clinician")
    detail = client.get(f"/v1/workflow/patients/{pid}", headers=headers).json()
    assert detail["profile"]["birads"] == "4A"
    assert detail["events"][0]["detail"]["clinical_profile"]["birads"] == "4A"
    patients = client.get("/v1/workflow/patients", headers=headers).json()
    assert next(p for p in patients if p["id"] == pid)["profile"]["birads"] == "4A"
    assert client.put(path, json=payload | {"birads": None}, headers=headers).json()["birads"] is None
    assert client.get(path, headers=headers).json()["birads"] is None


def test_breast_clinical_profile_fields_and_rbac(system):
    client, actors = system
    pid_benign, _ = visit(client, actors)
    pid_malignant, _ = visit(client, actors)

    # Default uninitialized profile
    default = client.get(f"/v1/patients/{pid_benign}/breast-profile", headers=actors["clinician"])
    assert default.status_code == 200, default.text
    assert default.json()["is_initialized"] is False
    assert default.json()["lesion_nature"] == "pending"
    assert default.json()["management_stage"] == "stage1_assessment"

    # Screener cannot modify clinician breast profile
    benign_payload = {
        "lesion_nature": "benign",
        "management_stage": "stage2_benign",
        "er_status": None,
        "pr_status": None,
        "her2_status": None,
        "ki67_percent": None,
        "molecular_subtype": None,
        "pcr_response": "not_applicable",
        "recurrence_risk_score": 0.08,
        "recurrence_risk_level": "low",
        "clinical_summary": "模拟良性乳腺纤维腺瘤，建议定期观察随访。",
    }
    assert client.put(
        f"/v1/patients/{pid_benign}/breast-profile", json=benign_payload, headers=actors["screener"]
    ).status_code == 403

    # Clinician saves benign and malignant profiles
    r_benign = client.put(
        f"/v1/patients/{pid_benign}/breast-profile", json=benign_payload, headers=actors["clinician"]
    )
    assert r_benign.status_code == 200, r_benign.text
    assert r_benign.json()["is_initialized"] is True
    assert r_benign.json()["lesion_nature"] == "benign"

    malignant_payload = {
        "lesion_nature": "malignant",
        "management_stage": "stage2_malignant",
        "er_status": "positive",
        "er_percent": 80.0,
        "pr_status": "positive",
        "pr_percent": 65.0,
        "her2_status": "2+",
        "ki67_percent": 30.0,
        "molecular_subtype": "Luminal B",
        "pcr_response": "non_pCR",
        "recurrence_risk_score": 0.42,
        "recurrence_risk_level": "medium",
        "clinical_summary": "模拟浸润性导管癌，已记录免疫组化分型与新辅助疗效评估。",
    }
    r_malig = client.put(
        f"/v1/patients/{pid_malignant}/breast-profile", json=malignant_payload, headers=actors["clinician"]
    )
    assert r_malig.status_code == 200, r_malig.text
    body = r_malig.json()
    assert body["er_status"] == "positive" and body["ki67_percent"] == 30.0
    assert body["pcr_response"] == "non_pCR" and body["recurrence_risk_score"] == pytest.approx(0.42)

    # Workspace patient list reflects lesion_nature and management_stage
    listing = client.get("/v1/patients?limit=100", headers=actors["clinician"]).json()["items"]
    by_id = {item["id"]: item for item in listing}
    assert by_id[pid_benign]["lesion_nature"] == "benign"
    assert by_id[pid_benign]["management_stage"] == "stage2_benign"
    assert by_id[pid_malignant]["lesion_nature"] == "malignant"
    assert by_id[pid_malignant]["management_stage"] == "stage2_malignant"

    # Enrolled patient can read their own breast profile
    portal = post(client, actors, f"patients/{pid_malignant}/portal-account", {"password": "demo-password-123"}, who="admin")
    pt_token = client.post("/v1/auth/token", json={"username": portal["username"], "password": "demo-password-123"}).json()["access_token"]
    me = client.get("/v1/patients/me/breast-profile", headers={"Authorization": f"Bearer {pt_token}"})
    assert me.status_code == 200, me.text
    assert me.json()["molecular_subtype"] == "Luminal B"


def test_breast_clinical_conflict_warnings_and_patient_guard(system):
    client, actors = system

    # 1. Unreviewed patient: masked clinical/AI fields + pending guidance
    pid_pending, _ = visit(client, actors)
    portal_pending = post(client, actors, f"patients/{pid_pending}/portal-account", {"password": "demo-password-123"}, who="admin")
    tok_pending = client.post("/v1/auth/token", json={"username": portal_pending["username"], "password": "demo-password-123"}).json()["access_token"]

    me_pending = client.get("/v1/patients/me/breast-profile", headers={"Authorization": f"Bearer {tok_pending}"})
    assert me_pending.status_code == 200, me_pending.text
    assert me_pending.json()["review_status"] == "pending_review"
    assert me_pending.json()["is_initialized"] is False
    assert me_pending.json()["her2_status"] is None
    assert me_pending.json()["recurrence_risk_score"] is None
    assert me_pending.json()["patient_guidance"]["pathway"] == "pending"

    guide_pending = client.get("/v1/patients/me/breast-guidance", headers={"Authorization": f"Bearer {tok_pending}"})
    assert guide_pending.status_code == 200, guide_pending.text
    assert guide_pending.json()["review_status"] == "pending_review"
    for jargon_key in ("her2_status", "ki67_percent", "pcr_response", "recurrence_risk_score"):
        assert jargon_key not in guide_pending.json()

    # 2. Signed benign patient: no conflicts, benign observation guidance
    pid_benign, _ = visit(client, actors)
    r_benign = client.put(
        f"/v1/patients/{pid_benign}/breast-profile",
        json={
            "lesion_nature": "benign",
            "management_stage": "stage2_benign",
            "pcr_response": "not_applicable",
            "recurrence_risk_score": 0.08,
            "recurrence_risk_level": "low",
            "clinical_summary": "良性结节，定期超声观察。",
        },
        headers=actors["clinician"],
    )
    assert r_benign.status_code == 200
    assert r_benign.json()["conflict_warnings"] == []
    assert r_benign.json()["requires_manual_review"] is False

    portal_benign = post(client, actors, f"patients/{pid_benign}/portal-account", {"password": "demo-password-123"}, who="admin")
    tok_benign = client.post("/v1/auth/token", json={"username": portal_benign["username"], "password": "demo-password-123"}).json()["access_token"]
    guide_benign = client.get("/v1/patients/me/breast-guidance", headers={"Authorization": f"Bearer {tok_benign}"}).json()
    assert guide_benign["review_status"] == "clinician_signed"
    assert guide_benign["patient_guidance"]["pathway"] == "benign_observation"

    # 3. Signed malignant patient with cross-stage conflicts (HER2 2+, TNBC+low risk, non_pCR+high Ki67+low risk)
    pid_conflict, _ = visit(client, actors)
    r_conflict = client.put(
        f"/v1/patients/{pid_conflict}/breast-profile",
        json={
            "lesion_nature": "malignant",
            "management_stage": "stage2_benign",
            "er_status": "negative",
            "pr_status": "negative",
            "her2_status": "2+",
            "ki67_percent": 45.0,
            "molecular_subtype": "TNBC",
            "pcr_response": "non_pCR",
            "recurrence_risk_score": 0.15,
            "recurrence_risk_level": "low",
            "clinical_summary": "跨模块冲突测试病例。",
        },
        headers=actors["clinician"],
    )
    assert r_conflict.status_code == 200, r_conflict.text
    codes = {w["code"] for w in r_conflict.json()["conflict_warnings"]}
    assert r_conflict.json()["requires_manual_review"] is True
    assert {
        "HER2_EQUIVOCAL_FISH_REQUIRED",
        "TNBC_LOW_RISK_CONFLICT",
        "NON_PCR_HIGH_KI67_LOW_RISK_CONFLICT",
        "STAGE_NATURE_MISMATCH",
    }.issubset(codes)

    # Patient view hides internal conflict warnings and translates to care guidance
    portal_conflict = post(client, actors, f"patients/{pid_conflict}/portal-account", {"password": "demo-password-123"}, who="admin")
    tok_conflict = client.post("/v1/auth/token", json={"username": portal_conflict["username"], "password": "demo-password-123"}).json()["access_token"]
    me_conflict = client.get("/v1/patients/me/breast-profile", headers={"Authorization": f"Bearer {tok_conflict}"}).json()
    # Critical conflict pauses deterministic conclusion for patient while hiding internal jargon
    assert me_conflict["review_status"] == "pending_review"
    assert me_conflict["conflict_warnings"] == []
    assert me_conflict["requires_manual_review"] is True
    assert me_conflict["patient_guidance"]["pathway"] == "pending"
    assert "待医生进一步复核确认" in me_conflict["patient_guidance"]["headline"]


def test_breast_workflow_shared_feedback_and_permissions(system):
    client, actors = system
    pid, _ = visit(client, actors)
    other, _ = visit(client, actors)
    portal = post(client, actors, f'patients/{pid}/portal-account', {'password': 'workflow-password-123'}, who='admin')
    token = client.post('/v1/auth/token', json={'username': portal['username'], 'password': 'workflow-password-123'}).json()['access_token']
    patient_headers = {'Authorization': 'Bearer ' + token}
    assert client.get(f'/v1/workflow/patients/{other}', headers=patient_headers).status_code == 404
    assert client.post(f'/v1/workflow/patients/{pid}/events', headers=patient_headers,
        json={'kind':'followup_plan','title':'forged','notes':'denied','date':'2026-12-20T10:00:00Z'}).status_code == 403
    events = f"/v1/workflow/patients/{pid}/events"
    missing = client.post(events, headers=actors["clinician"],
                          json={"kind": "followup_plan", "title": "exam", "date": "2027-01-01T12:00:00Z"})
    assert missing.status_code == 409 and missing.json()["detail"]["code"] == "NOT_READY"
    assert client.put(f"/v1/patients/{pid}/breast-profile", headers=actors["clinician"],
                      json={"lesion_nature": "benign"}).status_code == 200
    plan = post(client, actors, f'workflow/patients/{pid}/events',
        {'kind':'followup_plan','title':'演示复查安排','notes':'人工录入','date':'2026-12-20T18:00:00+08:00'}, who='clinician')
    plans_path = f'/v1/patients/{pid}/followup-plans'
    planned = client.get(plans_path, headers=actors['clinician'])
    assert planned.status_code == 200, planned.text
    assert [(item['id'], item['status']) for item in planned.json()] == [(plan['id'], 'planned')]
    assert planned.json()[0]['scheduled_at'] == '2026-12-20T10:00:00Z'
    feedback = client.post(f'/v1/workflow/patients/{pid}/events', headers=patient_headers,
        json={'kind':'feedback','title':'患者反馈','notes':'虚构症状记录','pain':2,'related_id':plan['id']})
    assert feedback.status_code == 201, feedback.text
    review = post(client, actors, f'workflow/patients/{pid}/events',
        {'kind':'task_complete','title':'医生复评','notes':'虚构复评','related_id':feedback.json()['id']}, who='clinician')
    timeline = client.get(f'/v1/workflow/patients/{pid}', headers=patient_headers).json()
    assert {event['id'] for event in timeline['events']} >= {plan['id'], feedback.json()['id'], review['id']}
    completed = client.get(plans_path, headers=actors['clinician'])
    assert completed.status_code == 200, completed.text
    assert [(item['id'], item['status']) for item in completed.json()] == [(plan['id'], 'completed')]
    assert client.post(f'/v1/workflow/patients/{other}/events', headers=patient_headers,
        json={'kind':'message','title':'forged','notes':'denied'}).status_code == 404
    assert client.post(f'/v1/workflow/patients/{pid}/events', headers=patient_headers,
        json={'kind':'feedback','title':'invalid score','pain':99}).status_code == 422


def test_breast_workflow_document_validation_and_isolation(system):
    import base64
    from io import BytesIO
    from PIL import Image
    client, actors = system
    pid, _ = visit(client, actors)
    other, _ = visit(client, actors)
    buf = BytesIO()
    Image.new("RGB", (16, 16)).save(buf, "PDF")
    sample_pdf = buf.getvalue()
    document = post(client, actors, f'workflow/patients/{pid}/events',
        {'kind':'document','title':'仿真检查报告','filename':'demo.pdf','mime':'application/pdf',
         'content':base64.b64encode(sample_pdf).decode(),'notes':'虚构文件'})
    detail = client.get(f'/v1/workflow/patients/{pid}', headers=actors['clinician']).json()
    for event in (document, detail['events'][0]):
        assert 'content' not in event['detail']
        assert event['detail']['filename'] == 'demo.pdf'
        assert event['detail']['mime'] == 'application/pdf'
        assert event['detail']['size_bytes'] == len(sample_pdf)
        assert event['detail']['download_id'] == document['id']
    download = client.get(f'/v1/workflow/patients/{pid}/files/{document["id"]}', headers=actors['clinician'])
    assert download.status_code == 200 and download.content == sample_pdf
    assert download.headers['content-type'] == 'application/pdf'
    assert client.get(f'/v1/workflow/patients/{other}/files/{document["id"]}', headers=actors['clinician']).status_code == 404
    assert client.post(f'/v1/workflow/patients/{pid}/events', headers=actors['screener'],
        json={'kind':'document','title':'invalid','mime':'image/png','content':base64.b64encode(b'<svg/>').decode()}).status_code == 422
    assert client.post(f'/v1/workflow/patients/{pid}/events', headers=actors['screener'],
        json={'kind':'document','title':'stub pdf','mime':'application/pdf','content':base64.b64encode(b'%PDF-1.4\n%%EOF').decode()}).status_code == 422
    assert client.post('/v1/demo-session', json={'role':'clinician'}).status_code == 403


def test_breast_followup_generation_handles_unknown_and_retries(system):
    client, actors = system
    pid, _ = visit(client, actors)
    profile_path = f"/v1/patients/{pid}/breast-profile"
    plans_path = f"/v1/patients/{pid}/followup-plans"
    generate_path = plans_path + "/generate"
    clinician = actors["clinician"]
    profile = {
        "lesion_nature": "malignant",
        "management_stage": "stage2_malignant",
        "er_status": "negative",
        "pr_status": "negative",
        "her2_status": "3+",
        "ki67_percent": 35,
    }
    for receptor, unresolved in (("er_status", "unknown"), ("pr_status", "unknown"),
                                 ("her2_status", "unknown"), ("her2_status", "2+")):
        saved = client.put(profile_path, headers=clinician, json=profile | {receptor: unresolved})
        assert saved.status_code == 200, saved.text
        refused = client.post(generate_path, headers=clinician)
        assert refused.status_code == 409, refused.text
    assert client.get(plans_path, headers=clinician).json() == []

    assert client.put(profile_path, headers=clinician, json=profile).status_code == 200
    denied = client.post(generate_path, headers=actors["screener"])
    assert denied.status_code == 403, denied.text
    generated = client.post(generate_path, headers=clinician)
    assert generated.status_code == 201, generated.text
    plans = generated.json()
    assert len(plans) == 11
    assert {item["recurrence_risk_level"] for item in plans} == {"high"}
    assert all(item["assessment_id"] is None and item["source_encounter_id"] is None for item in plans)
    assert client.post(generate_path, headers=clinician).json() == plans
    assert client.get(plans_path, headers=clinician).json() == plans

    portal = post(client, actors, f"patients/{pid}/portal-account", {"password": "workflow-password-789"}, who="admin")
    login = client.post("/v1/auth/token", json={"username": portal["username"], "password": "workflow-password-789"})
    assert login.status_code == 200, login.text
    patient_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    workflow = client.get(f"/v1/workflow/patients/{pid}", headers=patient_headers)
    assert workflow.status_code == 200, workflow.text
    data = workflow.json()
    assert data["profile"]["patient_guidance"]["pathway"] == "malignant_care"
    assert {item["id"] for item in data["events"] if item["kind"] == "followup_plan"} == {
        item["id"] for item in plans
    }


def test_recurring_tasks_are_independent_and_retries_are_safe(system):
    client, actors = system
    pid, _ = visit(client, actors)
    doctor = actors["clinician"]
    saved = client.put(f"/v1/patients/{pid}/breast-profile", headers=doctor,
                       json={"lesion_nature": "malignant", "management_stage": "stage3_followup"})
    assert saved.status_code == 200
    url = f"/v1/workflow/patients/{pid}"
    events = url + "/events"
    request = {"kind": "followup_plan", "title": "schedule", "date": "2027-01-31T09:30:00+08:00",
               "request_id": str(uuid4()), "tasks": [{"title": "monthly", "frequency": "monthly"},
                                                     {"title": "daily", "frequency": "daily"}]}
    first = client.post(events, headers=doctor, json=request)
    assert first.status_code == 201, first.text
    assert client.post(events, headers=doctor, json=request).json()["id"] == first.json()["id"]
    assert client.post(events, headers=doctor, json=request | {"notes": "changed"}).status_code == 409
    assert client.post(events, headers=doctor, json=request | {"tasks": []}).status_code == 409
    message = {"kind": "message", "title": "plan reminder", "request_id": str(uuid4())}
    original = client.post(events, headers=doctor, json=message)
    assert original.status_code == 201
    conflicting_plan = request | {"request_id": message["request_id"]}
    assert client.post(events, headers=doctor, json=conflicting_plan).status_code == 409
    assert client.post(events, headers=doctor, json=message).json()["id"] == original.json()["id"]

    def plans():
        return [e for e in client.get(url, headers=doctor).json()["events"] if e["kind"] == "followup_plan"]

    assert len(plans()) == 2
    account = post(client, actors, f"patients/{pid}/portal-account", {"password": "workflow-test-pass"}, who="admin")
    token = client.post("/v1/auth/token", json={"username": account["username"], "password": "workflow-test-pass"})
    patient = {"Authorization": "Bearer " + token.json()["access_token"]}
    feedback = {"kind": "feedback", "title": "checked", "related_id": first.json()["id"]}
    checkin = client.post(events, headers=patient, json=feedback)
    assert checkin.status_code == 201
    review = {"kind": "task_complete", "title": "review", "related_id": checkin.json()["id"]}
    assert len(plans()) == 3
    assert client.post(events, headers=doctor, json=review).status_code == 201
    assert client.post(events, headers=doctor, json=review).status_code == 409
    assert client.post(events, headers=patient, json=feedback).status_code == 409
    assert len(plans()) == 3
    feb = next(e for e in plans() if e["detail"]["period"] == 1)
    assert feb["detail"]["date"] == "2027-02-28T09:30:00+08:00"
    assert client.post(events, headers=patient, json=feedback | {"related_id": feb["id"]}).status_code == 201
    assert any(e["detail"]["date"] == "2027-03-31T09:30:00+08:00" for e in plans())
    daily = [e for e in plans() if e["title"] == "daily"]
    assert len(daily) == 1
    assert client.post(events, headers=patient, json=feedback | {"related_id": daily[0]["id"]}).status_code == 201
    assert any(e["detail"]["date"] == "2027-02-01T09:30:00+08:00" for e in plans())
    assert client.post(events, headers=doctor, json={"kind": "task_complete", "title": "orphan"}).status_code == 422


def test_field_conversion_and_report_deltas():
    from app.breast_triage.cohort_convert import convert_rows
    from app.breast_rules import extract
    from pathlib import Path
    import runpy
    compare = runpy.run_path(str(Path(__file__).resolve().parents[2] / "ai_models/breast-pcr/src/report_compare.py"))
    result = compare["compare_reports"]({"er_percent": 0}, {"er_percent": 30})
    er = next(row for row in result["rows"] if row["field"] == "er_percent")
    assert er["change"] == "增加" and "无法计算" in er["note"]
    fields = extract("ER:12.5% PR:10% HER2:1+ Ki-67:<1%")
    assert fields["er_percent"] == 12.5
    assert fields["ki67"] is None and fields["ki67_raw"] == "<1%"
    assert extract("Ki-67:12.5%")["ki67"] == 12.5
    assert extract("Ki-67:10-20%")["ki67"] is None
    rows = [{"patient_id": "P1", "abnormality_id": "1", "side": side, "pathology": label, "ki67": "0%"}
            for side, label in [("L", "BENIGN"), ("R", "MALIGNANT")]]
    results, stats = convert_rows(rows + [rows[0]])
    assert stats["kept"] == 2 and stats["duplicate"] == 1
    assert all(item["receptors"]["ki67_percent"] == 0 for item in results)


def test_appointment_requires_date_and_single_cancellation(system):
    client, actors = system
    pid, _ = visit(client, actors)
    url = f"/v1/workflow/patients/{pid}/events"
    def send(payload):
        return client.post(url, headers=actors["clinician"], json=payload)

    appointment = {"kind": "appointment", "title": "visit"}
    invalid = send(appointment)
    assert invalid.status_code == 422 and invalid.json()["detail"]["code"] == "VALIDATION_ERROR"
    saved = send(appointment | {"date": "2027-01-01T00:00:00Z"})
    assert saved.status_code == 201
    cancel = {"kind": "appointment_cancel", "title": "cancel",
              "related_id": saved.json()["id"], "request_id": str(uuid4())}
    first = send(cancel)
    assert first.status_code == 201 and send(cancel).json()["id"] == first.json()["id"]
    other = send(appointment | {"date": "2027-01-02T00:00:00Z"})
    assert other.status_code == 201
    second_cancel = cancel | {"related_id": other.json()["id"]}
    assert send(second_cancel).status_code == 409
    assert send(second_cancel | {"request_id": str(uuid4())}).status_code == 201
    assert send({"kind": "message", "title": "changed", "request_id": cancel["request_id"]}).status_code == 409
    for request_id in (None, str(uuid4())):
        duplicate = send(cancel | {"request_id": request_id})
        assert duplicate.status_code == 409 and duplicate.json()["detail"]["code"] == "NOT_READY"


def test_retire_only_obsolete_rule_templates(system):
    client, actors = system
    pid, _ = visit(client, actors)
    doctor = actors["clinician"]
    profile = f"/v1/patients/{pid}/breast-profile"
    plans = f"/v1/patients/{pid}/followup-plans"
    workflow = f"/v1/workflow/patients/{pid}"
    def save(**data):
        assert client.put(profile, headers=doctor, json=data).status_code == 200

    save(lesion_nature="benign")
    old = client.post(plans + "/generate", headers=doctor).json()
    assert len(old) == 3
    manual = client.post(workflow + "/events", headers=doctor,
                         json={"kind": "followup_plan", "title": "manual", "date": "2027-01-01T12:00:00Z"})
    assert manual.status_code == 201
    save(lesion_nature="malignant", er_status="negative", pr_status="negative", her2_status="3+", ki67_percent=35)
    assert [p["id"] for p in client.get(plans, headers=doctor).json()] == [manual.json()["id"]]
    new = client.post(plans + "/generate", headers=doctor).json()
    assert new and all(p["lesion_nature"] == "malignant" for p in new)
    save(lesion_nature="excluded")
    assert [p["id"] for p in client.get(plans, headers=doctor).json()] == [manual.json()["id"]]
    events = client.get(workflow, headers=doctor).json()["events"]
    assert {e["id"] for e in events if e["kind"] == "followup_cancelled"} == {p["id"] for p in old + new}
    stale = {"kind": "feedback", "title": "late", "related_id": new[0]["id"]}
    assert client.post(workflow + "/events", headers=doctor, json=stale).status_code == 409


def test_seed_repairs_missing_portal_without_overwriting_profile(system):
    from pathlib import Path
    from scripts.seed_breast_demo import seed_case

    client, actors = system
    cases = json.loads((Path(__file__).parents[2] / "docs/demo-cases-breast-v1.json").read_bytes())["cases"]

    def seed(case):
        return seed_case(client, actors["screener"], actors["clinician"], actors["admin"], case)

    first = [seed(case) for case in cases]
    assert {row["lesion_nature"] for row in first} == {"benign", "malignant", "pending"}
    for case, row in zip(cases, first):
        again = seed(case)
        assert again["patient_id"] == row["patient_id"] and again["encounter_id"] == row["encounter_id"]
        assert again["portal_username"] is None
    pid = first[0]["patient_id"]
    assert client.delete(f"/v1/patients/{pid}/portal-account", headers=actors["admin"]).status_code == 204
    assert client.put(f"/v1/patients/{pid}/breast-profile", headers=actors["clinician"],
                      json={"lesion_nature": "excluded"}).status_code == 200
    repaired = seed(cases[0])
    assert repaired["patient_id"] == pid and repaired["portal_username"]
    assert repaired["lesion_nature"] == "excluded"


def test_workflow_capabilities_and_admin_demo_impersonation(system):
    from pathlib import Path
    from scripts.seed_breast_demo import seed_case

    client, actors = system
    caps = client.get("/v1/workflow/capabilities")
    assert caps.status_code == 200
    assert caps.json() == {"local_demo": False, "admin_demo": True}

    assert client.post("/v1/admin/demo-impersonate", json={"role": "clinician"}).status_code == 401
    assert client.post("/v1/admin/demo-impersonate", headers=actors["clinician"],
                       json={"role": "clinician"}).status_code == 403

    cases = json.loads((Path(__file__).parents[2] / "docs/demo-cases-breast-v1.json").read_bytes())["cases"]
    seeded = [seed_case(client, actors["screener"], actors["clinician"], actors["admin"], case) for case in cases]

    doc_demo = client.post("/v1/admin/demo-impersonate", headers=actors["admin"],
                           json={"role": "clinician", "scenario": "malignant"})
    assert doc_demo.status_code == 200, doc_demo.text
    assert doc_demo.json()["role"] == "clinician"
    assert doc_demo.json()["demo"] is True
    doc_me = client.get("/v1/workflow/me", headers={"Authorization": f"Bearer {doc_demo.json()['access_token']}"})
    assert doc_me.status_code == 200 and doc_me.json()["role"] == "clinician"

    pt_demo = client.post("/v1/admin/demo-impersonate", headers=actors["admin"],
                          json={"role": "patient", "patient_id": seeded[0]["patient_id"]})
    assert pt_demo.status_code == 200, pt_demo.text
    assert pt_demo.json()["role"] == "patient"
    assert pt_demo.json()["patient_id"] == seeded[0]["patient_id"]
    pt_me = client.get("/v1/workflow/me", headers={"Authorization": f"Bearer {pt_demo.json()['access_token']}"})
    assert pt_me.status_code == 200 and pt_me.json()["patient_id"] == seeded[0]["patient_id"]
