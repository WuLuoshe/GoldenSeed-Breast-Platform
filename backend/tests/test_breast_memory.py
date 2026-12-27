import asyncio
import sqlite3
from contextlib import closing, contextmanager

import httpx
import pytest


@pytest.fixture
def memory(tmp_path, monkeypatch):
    from app.auth import Actor
    from app.breast_memory import service
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "1")
    monkeypatch.delenv("AGENT_HINDSIGHT_URL", raising=False)
    return service, Actor("a", "admin")


def add(service, actor, tag="随访", kind="experience"):
    from app.breast_memory.contracts import RetainIn
    return asyncio.run(service.retain(actor, RetainIn(
        bank_id=service.PUBLIC, content="复查之前核对预约资料", tags=[tag],
        kind=kind, confirm_no_phi=True)))


def reflect(service, actor):
    from app.breast_memory.contracts import ReflectIn
    return service.reflect(actor, ReflectIn(bank_id=service.PUBLIC, confirm_no_phi=True))


def test_listing_uses_one_snapshot_during_concurrent_delete(memory, monkeypatch):
    service, actor = memory
    saved = add(service, actor)
    connect = service.store.connection
    deleted = []

    # A second worker has its own process lock. Commit after COUNT, before LIMIT.
    def delete_before_page(sql):
        if not deleted and sql.startswith("SELECT * FROM memory_items"):
            with closing(sqlite3.connect(service.store.db_path())) as writer, writer:
                deleted.append(writer.execute("DELETE FROM memory_items WHERE id=?", (saved["id"],)).rowcount)

    @contextmanager
    def traced_read():
        with connect() as db:
            db.set_trace_callback(delete_before_page)
            yield db

    monkeypatch.setattr(service.store, "connection", traced_read)
    page = service.listing(actor)
    assert deleted == [1]
    assert page["total"] == len(page["items"]) == 1
    assert page["items"][0]["id"] == saved["id"]
    assert service.listing(actor) == {"items": [], "total": 0}


def test_reflect(memory):
    service, actor = memory
    add(*memory, kind="observation")
    first = add(*memory)
    assert reflect(*memory) == dict(scanned=1, created=0, updated=0)
    second = add(*memory)
    assert reflect(*memory) == dict(scanned=2, created=1, updated=0)
    previous, = service.listing(actor, kind="mental_model")["items"]
    assert previous["version"] == 1
    assert previous["provenance_ids"] == sorted([first["id"], second["id"]])
    assert first["content"] not in previous["content"]
    assert reflect(*memory) == dict(scanned=2, created=0, updated=0)
    add(*memory)
    assert reflect(*memory) == dict(scanned=3, created=0, updated=1)
    current, = service.listing(actor, kind="mental_model")["items"]
    assert current["version"] == 2 and current["supersedes_id"] == previous["id"]
    with service.store.connection() as db:
        assert db.execute("SELECT status FROM memory_items WHERE id=?", (previous["id"],)).fetchone()[0] == "superseded"
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


@pytest.mark.parametrize("tag", ["BI-RADS", "建议用药", "随访"])
def test_hints(memory, tag, monkeypatch):
    from app.auth import Actor
    service, actor = memory
    for _ in range(2):
        add(*memory, tag)
    assert asyncio.run(service.recall_hints(actor, "随访")) == []
    reflect(*memory)
    hints = asyncio.run(service.recall_hints(actor, "随访"))
    assert len(hints) == 1 and len(hints[0]) <= 300
    patient = Actor("b", "patient")
    assert asyncio.run(service.recall_hints(patient, "随访")) == (hints if tag == "随访" else [])
    assert asyncio.run(service.recall_hints(actor, "姓名")) == []
    monkeypatch.setenv("AGENT_MEMORY_ENABLED", "0")
    assert asyncio.run(service.recall_hints(actor, "随访")) == []


@pytest.mark.parametrize("name", ["Demo.db", "other.db"])
def test_isolation(memory, monkeypatch, tmp_path, name):
    service, actor = memory
    path = tmp_path / name
    if name == "other.db":
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE unrelated(id)")
        db.close()
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(path))
    assert not service.status(actor)["enabled"]
    assert asyncio.run(service.recall_hints(actor, "随访")) == []
    assert path.exists() == (name == "other.db")


@pytest.mark.parametrize("fault", ["timeout", "http", "json"])
def test_mirror(memory, monkeypatch, fault):
    service, actor = memory
    adapter = service.hindsight
    original = adapter.mirror
    requests = []

    def handle(request):
        requests.append(request)
        requests[-1].extensions["committed"] = service.listing(actor)["total"]
        if fault == "timeout":
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(500 if fault == "http" else 200, text="invalid")

    async def fake(item):
        await original(item, transport=httpx.MockTransport(handle))

    monkeypatch.setattr(adapter, "mirror", fake)
    asyncio.run(fake({"content": "随访", "bank_id": "test", "id": "test"}))
    assert not requests
    monkeypatch.setenv("AGENT_HINDSIGHT_URL", "https://memory.invalid")
    add(*memory)
    assert service.listing(actor)["total"] == 1
    asyncio.run(fake({"content": "姓名", "bank_id": "test", "id": "test"}))
    assert asyncio.run(service.recall_hints(actor, "电话")) == []
    assert len(requests) == 1
    assert requests[0].extensions["committed"] == 1


def test_distinct_clusters_and_unrelated_rows(memory):
    from app.breast_memory.contracts import RetainIn
    service, actor = memory
    for content in ["核对随访预约时间", "检查报告资料完整性"] * 2 + ["摘要"]:
        asyncio.run(service.retain(actor, RetainIn(
            bank_id=service.PUBLIC, content=content, kind="experience", confirm_no_phi=True)))
    assert reflect(*memory) == dict(scanned=5, created=2, updated=0)
    assert reflect(*memory) == dict(scanned=5, created=0, updated=0)
    assert service.listing(actor, kind="mental_model")["total"] == 2


def test_chat_does_not_create_database(memory):
    service, actor = memory
    assert asyncio.run(service.recall_hints(actor, "随访")) == []
    assert not service.store.db_path().exists()
