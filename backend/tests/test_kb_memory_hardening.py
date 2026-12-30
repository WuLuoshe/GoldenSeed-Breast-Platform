import asyncio
import socket
import ssl
import time
import zipfile
from io import BytesIO
from unittest.mock import MagicMock
from urllib.parse import urlsplit

import httpx
import pytest

from test_breast_memory import add, memory, reflect


def test_tls_and_truncation(monkeypatch):
    from app.breast_kb import parsers as p
    context = ssl.create_default_context()
    wrap = context.wrap_socket
    monkeypatch.setattr(context, "wrap_socket", lambda sock, **kw: wrap(sock, do_handshake_on_connect=False, **kw))
    monkeypatch.setattr(p.ssl, "create_default_context", lambda: context)
    conn = MagicMock()
    monkeypatch.setattr(p.http.client, "HTTPConnection", lambda *args, **kw: conn)
    response = conn.getresponse.return_value.__enter__.return_value
    response.status, response.chunked = 200, False
    response.read.return_value = b"ok"
    for size in (2, 3):
        response.headers = {"Content-Length": str(size)}
        raw, peer = socket.socketpair()
        with raw, peer:
            monkeypatch.setattr(p.socket, "create_connection", lambda *args, **kw: raw)
            conn.close.side_effect = lambda: conn.sock.close()
            args = urlsplit("https://example.org"), "example.org", 443, "8.8.8.8", time.monotonic()+5
            if size == 2:
                assert p._request_once(*args)[2] == b"ok"
            else:
                with pytest.raises(p.Problem) as exc:
                    p._request_once(*args)
                assert exc.value.status_code == 422


def test_url_before_each_hop(monkeypatch):
    from app.breast_kb import parsers as p
    good = "https://example.org/guide?q=follow+up"
    bad = "https://example.org/?q=138%252A1234%252A5678"
    calls = []
    monkeypatch.setattr(p, "_resolve_public_ips", lambda *a: calls.append(a) or ["8.8.8.8"])
    monkeypatch.setattr(p, "_request_once", lambda *a: (302, {"Location": bad}, b""))
    for url in (bad, good):
        with pytest.raises(p.Problem) as exc:
            p.parse_url(url)
        assert exc.value.code == "KB_PHI_DETECTED"
    assert len(calls) == 1
    assert p.safe_source_url(good) == good and p.safe_source_url(bad) is None


def test_markdown_linear():
    from app.breast_kb.parsers import markdown
    line = "[" * 20000
    start = time.perf_counter()
    assert list(markdown(line)) == [(False, line)]
    assert time.perf_counter() - start < .1
    assert list(markdown("![alt](x) [name](y)")) == [(False, "alt name")]


def test_docx_nested(monkeypatch):
    from app.breast_kb import parsers as p
    data = BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("word/document.xml", "<doc><p><t>A</t><p><t>B</t></p></p></doc>")
    assert p.docx(data.getvalue())[0].text == "A\nB"
    monkeypatch.setattr(p, "KB_MAX_TEXT_CHARS", 1)
    with pytest.raises(p.Problem) as exc:
        p.docx(data.getvalue())
    assert exc.value.status_code == 413


def test_guards():
    from app.breast_kb.phi_guard import scan_kb_phi
    from app.breast_memory import guard
    from app.domain import Problem
    scan_kb_phi("电话随访及出生体重")
    for value in ("138·1234·5678", "138:0000:0000", "138*1234*5678", "138、2345、6789",
                  "身分證", "電\u0301話", "護照", "电话随访138—1234—5678", "出生体重 出生日期"):
        for check in (guard.clean, scan_kb_phi):
            with pytest.raises(Problem):
                check(value)


def test_rebuild_and_joined_tags(memory):
    service, actor = memory
    add(*memory, tag="138")
    add(*memory, tag="2345")
    reflect(*memory)
    extra = add(*memory, tag="6789")
    assert reflect(*memory)["updated"] == 1
    model, = service.listing(actor, kind="mental_model")["items"]
    assert not model["tags"] and "138" not in model["content"]
    service.delete(actor, extra["id"])
    assert not service.listing(actor, kind="mental_model")["items"]
    assert reflect(*memory)["created"] == 1


def test_reflect_limit(memory):
    service, actor = memory
    with service.store.connection(write=True) as db:
        for i in range(201):
            service.insert(db, actor, service.PUBLIC, "experience", "核对预约资料", [])
    assert reflect(*memory)["scanned"] == 200


def test_snapshot_and_dimension(tmp_path, monkeypatch):
    from app.breast_kb import retriever, store
    monkeypatch.setenv("AGENT_KB_PATH", str(tmp_path / "kb.db"))

    def add_doc(key):
        doc = dict(id=key, scope="public", title="超声", source_type="note", filename=None,
                   media_type=None, source_url=None, content_sha256="a"*64, byte_size=12, char_count=4,
                   chunk_count=1, tags=[], created_by="a", created_by_role="clinician",
                   created_at="2026-01-01T00:00:00Z")
        store.insert_document(doc, [retriever.ChunkDraft(0, "检查", "超声检查", 0, 4)])
        return key

    key = add_doc("first")
    original = store.rows

    def switch(db, sql, args):
        result = original(db, sql, args)
        if sql.startswith("SELECT * FROM kb_documents"):
            with store.connection(True) as writer:
                writer.execute("UPDATE kb_documents SET scope='clinical_staff' WHERE id=?", (key,))
                writer.execute("UPDATE kb_chunks SET text='private' WHERE doc_id=?", (key,))
        return result

    with monkeypatch.context() as patch:
        patch.setattr(store, "rows", switch)
        doc, chunks = store.get_document_with_chunks(key, ["public"])
    assert doc["scope"] == "public" and chunks[0]["text"] == "超声检查"
    assert store.get_document_with_chunks(key, ["public"]) == (None, [])
    other = add_doc("other")
    assert store.set_embeddings([(chunks[0]["id"], bytes(8), doc["title"])], "model") == 1
    assert store.set_embeddings([(store.get_chunks(other)[0]["id"], bytes(4), doc["title"])], "model") == 0


def test_remote_limits(monkeypatch):
    from app.breast_kb import embeddings as e
    from app.breast_memory import hindsight

    class Stream(httpx.SyncByteStream):
        def __iter__(self):
            yield b"123"
            yield b"45"
            pytest.fail("read past cap")

    real = httpx.Client
    transport = httpx.MockTransport(lambda req: httpx.Response(200, stream=Stream()))
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=transport, **kw))
    monkeypatch.setattr(e, "_MAX_RESPONSE_BYTES", 4)
    with pytest.raises(e.EmbeddingUnavailable):
        e.OllamaEmbeddingProvider().embed_query("test")

    class Remote(httpx.AsyncByteStream):
        async def __aiter__(self):
            pytest.fail("mirror read response")
            yield b""

    monkeypatch.setenv("AGENT_HINDSIGHT_URL", "https://example.org")
    transport = httpx.MockTransport(lambda req: httpx.Response(200, stream=Remote()))
    asyncio.run(hindsight.mirror(dict(content="复查预约", id="one", bank_id="public"), transport=transport))
