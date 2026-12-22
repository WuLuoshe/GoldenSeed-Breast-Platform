import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from test_system import system


@pytest.fixture
def corpus(system, tmp_path, monkeypatch):
    from app.breast_agent.cache import reset_cache
    from app.breast_kb import retriever, store
    monkeypatch.setenv("AGENT_KB_PATH", str(tmp_path / "kb.sqlite"))
    reset_cache()
    retriever.clear_index_cache()
    def add(scope="public"):
        doc = dict(id=str(uuid4()), scope=scope, title="超声", source_type="note", filename=None,
                   media_type=None, source_url=None, content_sha256="a"*64, byte_size=12, char_count=4,
                   chunk_count=1, tags=[], created_by=str(uuid4()), created_by_role="clinician",
                   created_at="2026-01-01T00:00:00Z")
        store.insert_document(doc, [retriever.ChunkDraft(0, "检查", "超声检查", 0, 4)])
        return doc["id"]
    return store, add, add()


def test_atomic_snapshot(corpus, monkeypatch):
    store, add, old = corpus
    scopes = ["public"]
    original = store.corpus_version(scopes)
    version = store._version
    def replace(db, scopes):
        before = version(db, scopes)
        store.delete_document(old)
        add()
        return before
    with monkeypatch.context() as m:
        m.setattr(store, "_version", replace)
        stamp, chunks = store.corpus_snapshot(scopes)
    assert stamp == original != store.corpus_version(scopes)
    assert chunks[0]["doc_id"] == old
    for invalid in ([], ["private"]):
        with pytest.raises(ValueError):
            store.corpus_version(invalid)


def search(role="patient", query="超声"):
    from app.breast_kb.service import search_hits
    return asyncio.run(search_hits(SimpleNamespace(role=role), query, use_cache=True))


def test_scope_index_and_basic(corpus, monkeypatch):
    from app.breast_kb import retriever as r
    from app.breast_agent.cache import cache_stats
    store, add, old = corpus
    add("clinical_staff")
    chunks = store.all_chunks(["clinical_staff", "public"])
    index = r.build_index(chunks)
    for query in ("超声", "彩超", "无匹配", "检查"):
        assert r.enhanced_search_indexed(index, query, 5) == r.enhanced_search(chunks, query, 5)
    assert len(search("clinician")) == 2
    hit, = search()
    hit.snippet = "mutated"
    assert search()[0].snippet != "mutated"
    assert cache_stats()["kb"]["hits"] == 1
    assert search(query="彩超") and r.index_cache_stats()["hits"] == 1
    monkeypatch.setenv("AGENT_KB_RETRIEVER_MODE", "basic")
    monkeypatch.setattr(r, "get_cached_index", lambda *a: pytest.fail("index accessed"))
    assert search()[0].match_score is None


def test_snapshot_key_race(corpus, monkeypatch):
    from app.breast_agent.cache import cache_stats
    store, add, old = corpus
    snapshot = store.corpus_snapshot
    def replace(scopes):
        store.delete_document(old)
        add()
        return snapshot(scopes)
    with monkeypatch.context() as m:
        m.setattr(store, "corpus_snapshot", replace)
        fresh = search()
    assert str(fresh[0].doc_id) != old and search() == fresh
    assert cache_stats()["kb"]["hits"] == 1
    store.delete_document(str(fresh[0].doc_id))
    assert search() == search() == []
    assert cache_stats()["kb"]["hits"] == 1
