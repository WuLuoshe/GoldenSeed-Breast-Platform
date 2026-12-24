import json
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from test_system import system
from test_breast_agent import case
from test_breast_kb_agent import isolated, kb
from test_breast_kb_scoped import documents


def test_transport_and_vectors(system, monkeypatch):
    from app.breast_kb import embeddings as e
    monkeypatch.delenv("AGENT_KB_EMBEDDING_ENABLED", raising=False)
    assert e.get_embedding_provider() is None
    monkeypatch.setenv("AGENT_KB_EMBEDDING_ENABLED", "yes")
    assert e.get_embedding_provider().model_id == "nomic-embed-text"
    assert e.pack([3, 4]) == np.array([.6, .8], dtype="<f4").tobytes()
    assert e.unpack(e.pack([3, 4])).dtype == np.dtype("<f4")
    for invalid in ([], [0], [np.nan], [np.inf], [[1]]):
        with pytest.raises(ValueError):
            e.pack(invalid)

    real_client = httpx.Client

    def client(**kwargs):
        assert kwargs == dict(timeout=3., trust_env=False, follow_redirects=False)
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    for suffix in ("", "/api/embed", "/v1", "/v1/embeddings"):
        def handler(request):
            assert json.loads(request.content) == dict(model="m", input=["a", "b"])
            if suffix.startswith("/v1"):
                assert request.url.path == "/v1/embeddings"
                return httpx.Response(200, json={"data": [dict(index=1, embedding=[2]),
                                                         dict(index=0, embedding=[1])]})
            assert request.url.path == "/api/embed"
            return httpx.Response(200, json={"embeddings": [[1], [2]]})

        provider = e.OllamaEmbeddingProvider("http://localhost" + suffix, "m")
        assert provider.embed_documents(["a", "b"]) == [[1], [2]]
    for error in (httpx.ReadTimeout("timeout"), httpx.ConnectError("down")):
        def handler(request):
            raise error
        with pytest.raises(e.EmbeddingUnavailable):
            provider.embed_query("q")
    for response in (httpx.Response(500), httpx.Response(200, text="bad"),
                     httpx.Response(200, json={"embeddings": [[]]}),
                     httpx.Response(200, json={"embeddings": [[1], [2]]})):
        with pytest.raises(e.EmbeddingUnavailable):
            handler = lambda request: response
            provider.embed_query("q")


def reindex(case, role="clinician", **body):
    client, headers, *_ = case
    return client.post("/v1/kb/embeddings/reindex", headers=headers[role], json=body or None)


@pytest.fixture
def provider(isolated, monkeypatch):
    from app.breast_kb import retriever
    fake = SimpleNamespace(model_id="m", embed_documents=lambda texts: [[3, 4] for _ in texts],
                           embed_query=lambda text: [3, 4])
    monkeypatch.setattr(retriever, "get_embedding_provider", lambda: fake)
    return fake


def test_reindex_access_and_errors(case, isolated, monkeypatch):
    from app.breast_kb import retriever
    monkeypatch.delenv("AGENT_KB_EMBEDDING_ENABLED", raising=False)
    assert reindex(case, "patient").status_code == 403
    assert reindex(case, limit=33).status_code == 422
    assert reindex(case).status_code == 503

    def down(texts):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(retriever, "get_embedding_provider",
                        lambda: SimpleNamespace(model_id="m", embed_documents=down))
    result = reindex(case)
    assert result.status_code == 503 and result.json()["detail"]["code"] == "KB_EMBEDDING_UNAVAILABLE"


def test_reindex_and_dense(case, provider, monkeypatch):
    from app.breast_kb import store, retriever as r
    from app.breast_agent.cache import cache_stats
    provider.embed_query = lambda text: pytest.fail("no dense rows")
    assert kb(case).json()["citations"]
    before = store.corpus_version(["public"], embedding_model="m")
    assert reindex(case, doc_ids=[documents(case)["public"]]).json() == dict(
        embedded=1, skipped=0, failed=0, model_id="m")
    assert before != store.corpus_version(["public"], embedding_model="m")
    assert r.index_cache_stats()["size"] == 0 and cache_stats()["kb"]["size"] == 0
    assert reindex(case, limit=1).json()["embedded"] == 1
    assert reindex(case).json()["embedded"] == 0
    rows = store.all_chunks(["public"], embedding_model="m")
    assert r.build_index(rows, "other").dense is None
    index = r.build_index(rows, "m")
    assert index.dense.dtype == np.float32
    corrupt = [dict(rows[0], embedding=blob) for blob in
               (None, b"bad", bytes(8), np.array([np.nan], dtype="<f4").tobytes(), rows[0]["embedding"][:4])]
    assert r.build_index(rows + corrupt, "m").mask.tolist() == [True] + [False] * len(corrupt)
    assert not store.stale_chunks("other", 16, ())
    search = r.enhanced_search_indexed
    assert search(index, "xyz", 5, [3, 4], "m")[0].match_score == .35
    assert not search(index, "xyz", 5, [4, -3], "m")
    assert not search(index, "xyz", 5, [3, 4], "other")
    assert not search(index, "xyz", 5, [1], "m")
    monkeypatch.setenv("AGENT_KB_RETRIEVER_MODE", "basic")
    assert not search(index, "xyz", 5, [3, 4], "m")
    assert kb(case).json()["citations"]


def test_dimension_mismatch_and_url_validation(case, provider, monkeypatch):
    from app.breast_kb import embeddings as e
    # Seed initial 2-D embeddings for model "m".
    assert reindex(case, limit=1).json() == dict(embedded=1, skipped=0, failed=0, model_id="m")
    # Provider switches to 3-D behind same model_id: second chunk must fail, not mix dims.
    provider.embed_documents = lambda texts: [[1, 2, 3] for _ in texts]
    assert reindex(case, limit=1).json() == dict(embedded=0, skipped=0, failed=1, model_id="m")
    # URL validation rejects non-http, userinfo, and fragments.
    for bad in ("file:///etc/passwd", "ftp://127.0.0.1", "http://user:pass@127.0.0.1:11434",
                "http://127.0.0.1:11434#frag"):
        with pytest.raises(e.EmbeddingUnavailable):
            e.OllamaEmbeddingProvider(bad, "m").embed_query("q")
    # Timeout env override stays bounded.
    monkeypatch.setenv("AGENT_KB_EMBEDDING_TIMEOUT_SECONDS", "12")
    assert e._timeout() == 12.0
    monkeypatch.setenv("AGENT_KB_EMBEDDING_TIMEOUT_SECONDS", "999")
    assert e._timeout() == 3.0


def test_kb_phi_parity_with_review_cases():
    from app.breast_kb.phi_guard import scan_kb_phi
    from app.domain import Problem
    for sample in ("010-1234-5678", "138/1234/5678", "138,1234,5678", "(010) 1234 5678",
                   "110105 1990 0101 1234", "abcdefab e29b 41d4 a716 abcdefabcdef",
                   "138\u301c1234\u301c5678", "138\u2e3a1234\u2e3a5678",
                   "姓\u0301名", "身分證", "電話 02-2345-6789", "名字：张三", "护照 E1234567"):
        with pytest.raises(Problem) as exc:
            scan_kb_phi(sample)
        assert exc.value.status_code == 422
    for safe in ("BI-RADS 4A，HER2 2+，Ki-67 20%，90%", "术后3个月复查超声", "ER/PR 阳性说明"):
        scan_kb_phi(safe)


def test_fallback_not_cached(case, provider):
    assert reindex(case).json()["embedded"] == 2

    def down(text):
        raise httpx.ReadTimeout("timeout")
    provider.embed_query = down
    lexical = kb(case, question="交接").json()["citations"]
    assert len(lexical) == 1
    provider.embed_query = lambda text: [3, 4]
    assert len(kb(case, question="交接").json()["citations"]) == 2
    provider.embed_query = lambda text: pytest.fail("hot cache")
    assert len(kb(case, question="交接").json()["citations"]) == 2


def test_concurrent_change_and_invalid_vector(case, provider):
    from app.breast_kb import store

    def change(texts):
        assert all("\n" in text for text in texts)
        store.update_document(documents_by_title[texts[0].split("\n")[0]], lambda doc: doc.update(title="新版"))
        return [[1], [0]]

    documents_by_title = documents(case)
    provider.embed_documents = change
    assert reindex(case).json() == dict(embedded=0, skipped=1, failed=1, model_id="m")
