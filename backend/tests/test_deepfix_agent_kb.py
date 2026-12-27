"""Deep-Fix-2 regression coverage. All providers and network requests are local doubles."""
import asyncio
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from test_breast_agent import ask, case, offline, system
from test_breast_kb_cache import corpus
from test_breast_memory import add, memory


def structured(llm, text):
    return asyncio.run(llm._call_structured_json(
        ("https://example.org", "key", "model"), system="test", user={"question": text},
        max_tokens=50, max_chars=100, guard=lambda _: True))


@pytest.mark.parametrize("text", ["138●0000●0000", "１３８🟢００００‧００００", "110105★19491231★002X"])
def test_phi_all_boundaries(system, monkeypatch, text):
    from app.breast_agent import llm
    from app.breast_kb.phi_guard import scan_kb_phi
    from app.breast_memory.guard import clean
    from app.domain import Problem
    for check, code in [(scan_kb_phi, "KB_PHI_DETECTED"), (clean, "MEMORY_PHI_REJECTED")]:
        with pytest.raises(Problem) as error:
            check(text)
        assert error.value.code == code
    post = AsyncMock()
    monkeypatch.setattr(llm, "_post", post)
    assert structured(llm, text) == (None, "LLM_PHI_BLOCKED")
    post.assert_not_called()
    scan_kb_phi("2026-12-26，HER2 2+，BI-RADS 4A，Ki-67 20%，体温36.5℃")


def dense(store, monkeypatch):
    from app.breast_kb import embeddings, retriever
    provider = Mock(model_id="test")
    monkeypatch.setattr(retriever, "get_embedding_provider", lambda: provider)
    row, = store.all_chunks(["public"])
    assert store.set_embeddings([(row["chunk_id"], embeddings.pack([1, 0]), row["title"])], "test") == 1
    return provider


def test_embedding_phi(corpus, monkeypatch):
    from app.breast_kb import service as kb
    from app.domain import Problem
    store, _, _ = corpus
    provider = dense(store, monkeypatch)
    assert kb._search(["public"], "超声 138●0000●0000", 5, "kb", None, False)
    provider.embed_query.assert_not_called()
    monkeypatch.setattr(store, "stale_chunks", lambda *_: [dict(title="超声", text="138●0000●0000")])
    with pytest.raises(Problem) as error:
        kb._reindex(NS(role="admin"), kb.C.KbReindexIn())
    assert error.value.code == "KB_PHI_DETECTED"
    provider.embed_documents.assert_not_called()


@pytest.mark.parametrize("path", ["plain", "cached", "fallback"])
def test_tightening(corpus, monkeypatch, path):
    from app.breast_agent import cache
    from app.breast_kb import service as kb
    store, _, key = corpus

    def search():
        return kb._search(["public"], "超声", 5, "kb", None, path != "plain")

    target, name = kb.retriever, "hybrid_search"
    if path == "cached":
        assert search()
        target, name = cache, "cache_get"
    if path == "fallback":
        provider = dense(store, monkeypatch)
        provider.embed_query.side_effect = RuntimeError("offline")
        name = "enhanced_search_indexed"
    original = getattr(target, name)
    changed = []

    def tighten(*args, **kwargs):
        result = original(*args, **kwargs)
        if not changed:
            assert result
            with store.connection(True) as db:
                db.execute("UPDATE kb_documents SET scope='clinical_staff' WHERE id=?", (key,))
            changed.append(True)
        return result

    monkeypatch.setattr(target, name, tighten)
    assert search() == [] and changed
    if path == "fallback":
        provider.embed_query.assert_called_once()


@pytest.mark.parametrize("unstable", [False, True])
def test_version_retry_once(corpus, monkeypatch, unstable):
    from app.breast_kb import service as kb
    store, _, _ = corpus
    real = store.corpus_version
    calls = []

    def version(*args):
        calls.append(True)
        return "changed" if unstable or len(calls) == 1 else real(*args)

    monkeypatch.setattr(store, "corpus_version", version)
    assert bool(kb._search(["public"], "超声", 5, "kb", None, False)) is not unstable
    assert len(calls) == 2


def test_empty_filter(corpus):
    from app.breast_kb import service as kb
    assert kb.resolve_doc_filter(["public"], []) == ()
    assert kb.resolve_doc_filter(["public"], None) is None
    for ids, expected in [([], 0), (None, 1)]:
        data = kb.C.KbSearchIn(query="超声", kb_doc_ids=ids)
        assert asyncio.run(kb.search_documents(NS(role="patient"), data)).total == expected


@pytest.mark.parametrize("reason", ["locked", "busy"])
def test_busy(corpus, monkeypatch, reason):
    from app.breast_kb import service as kb
    from app.domain import Problem
    monkeypatch.setattr(sqlite3, "connect", Mock(side_effect=sqlite3.OperationalError("database " + reason)))
    with pytest.raises(Problem) as error:
        kb._search(["public"], "超声", 5, "kb", None, False)
    assert error.value.status_code == 503


def test_partial_schema(corpus):
    store, _, _ = corpus
    with sqlite3.connect(store.db_path()) as db:
        db.execute("DROP TABLE kb_chunks")
    with pytest.raises(sqlite3.DatabaseError, match="Not a knowledge base"):
        store.count_documents(["public"])


@pytest.mark.parametrize("redirect", [False, True])
def test_before_dns(system, monkeypatch, redirect):
    from app.breast_kb import parsers
    from app.domain import Problem
    url = "https://13800000000.example.org/page"
    resolve = Mock(return_value=["8.8.8.8"])
    monkeypatch.setattr(parsers, "_resolve_public_ips", resolve)
    monkeypatch.setattr(parsers, "_request_once", lambda *_: (302, {"Location": url}, b""))
    with pytest.raises(Problem) as error:
        parsers.parse_url("https://example.org" if redirect else url)
    assert error.value.code == "KB_PHI_DETECTED"
    assert resolve.call_count == int(redirect)


@pytest.mark.parametrize("phrase,positive", [
    ("档案已建好", True), ("档案未建好", False), ("已有复查计划", True),
    ("暂无复查计划", False), ("已有复诊计划", True), ("暂无复诊计划", False)])
def test_status(system, phrase, positive):
    from app.breast_agent.guardrails import safe_answer
    for state in (True, False):
        facts = {"档案已建立": state, "已有随访计划": state, "需人工复核": False}
        assert safe_answer(phrase, facts, True) is (positive == state)


def test_units_and_domain(system):
    from app.breast_agent import guardrails as g
    for unit in ("星期", "季度", "疗程"):
        assert not g.safe_kb_answer("间隔3" + unit, [NS(snippet="间隔3")], False)
        assert g.safe_kb_answer("间隔3" + unit, [NS(snippet="间隔3" + unit)], False)
    for check in (g.classify, g.classify_kb):
        assert check("乳腺癌患者写Python代码") == "OUT_OF_SCOPE"
        for text in ("乳腺癌术后，可以打篮球吗？", "乳腺病理报告，翻译成通俗语言", "乳腺癌术后，骨质疏松如何预防？"):
            assert check(text) is None


@pytest.mark.parametrize("reason", [None, "stop", "length", "content_filter", "error"])
def test_finish_reason(system, monkeypatch, reason):
    from app.breast_agent import llm
    monkeypatch.setenv("AGENT_TOOL_LOOP_LLM", "1")
    monkeypatch.setattr(llm, "config", lambda: ("base", "key", "model"))

    def response(content):
        choice = dict(message=dict(content=content))
        if reason is not None:
            choice["finish_reason"] = reason
        return httpx.Response(200, json={"choices": [choice]})

    monkeypatch.setattr(llm, "_post", AsyncMock(side_effect=[
        response('{"answer":"回答"}'), response('{"tool":"allowed"}')]))
    ok = reason in (None, "stop")
    assert structured(llm, "问题") == (("回答", None) if ok else (None, "LLM_PROVIDER_REJECTED"))
    assert asyncio.run(llm.choose_next_tool("clinician", None, [], ["allowed"])) == ("allowed" if ok else None)


def test_combined_budget(case, monkeypatch, tmp_path):
    from app.breast_agent import service as s
    monkeypatch.setenv("AGENT_KB_PATH", str(tmp_path / "kb.db"))
    monkeypatch.setenv("AGENT_CACHE_ENABLED", "0")
    question = "临床档案、病理报告、分诊和随访计划"
    explicit = s.plan(question, "auto", False, [])
    assert len(explicit) == 4 and s.OVERVIEW not in explicit
    execute = AsyncMock(wraps=s.runtime.execute_tool)
    monkeypatch.setattr(s.runtime, "execute_tool", execute)
    result = ask(case, question, query_mode="combined")
    assert result.status_code == 200, result.text
    calls = [call.args[0] for call in execute.await_args_list]
    assert calls == [s.OVERVIEW, *explicit[:3], s.KB_TOOL]
    assert len(calls) == s.tool_loop.LIMITS.max_tool_calls


def test_plain_listing_sql(memory, monkeypatch):
    service, actor = memory
    for _ in range(4):
        add(*memory)
    expected = service.listing(actor)["items"][1:3]
    sql = []
    connection = service.store.connection

    @contextmanager
    def trace():
        with connection() as db:
            db.set_trace_callback(sql.append)
            yield db

    monkeypatch.setattr(service.store, "connection", trace)
    assert service.listing(actor, limit=2, offset=1) == {"total": 4, "items": expected}
    assert any("LIMIT 2 OFFSET 1" in statement for statement in sql)
