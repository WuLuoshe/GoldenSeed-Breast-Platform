import base64
import gzip
import io
import sqlite3
import zlib
from contextlib import closing
from uuid import uuid4

import pytest

from test_system import system
from test_breast_agent import case
from test_breast_kb import isolated, ROOT, NOTE


def test_phi(case):
    c, h, *_ = case
    staff = h["admin"]
    for value in [str(uuid4()), str(uuid4()).replace("-", ""), "550e8400–e29b–41d4–a716–446655440000",
                  "a@example.org", "a @ example.org", "foo@例子.公司",
                  "13812345678", "+8613812345678", "138-1234-5678", "138–1234–5678", "138 - 1234 - 5678",
                  "138.1234.5678", "138_1234_5678", "138  1234 5678", "010-12345678", "１３８\u200b１２３４５６７８",
                  "123456789012345678", "12345678901234567X", "110105491231123",
                  "DEMO-BREAST-123", "DEMO–BREAST–123", "姓名", "姓 名", "身份证", "手机号", "电话",
                  "住址", "出生", "生日", "患者ID", "患 者 ID", "病历号", "门诊号", "住院号", "就诊卡号", "病理号"]:
        r = c.post(ROOT+"/note", headers=staff, json=dict(NOTE, content=value))
        assert r.status_code == 422 and r.json()["detail"]["code"] == "KB_PHI_DETECTED"
        assert value not in r.text
    safe = "ER PR HER2 2+ Ki-67 BI-RADS 4A 90% 5 年随访"
    r = c.post(ROOT+"/note", headers=staff, json=dict(NOTE, content=safe))
    assert r.status_code == 201
    path = ROOT+"/"+r.json()["id"]
    for change in [{"title": "姓名"}, {"tags": ["电话"]}, {"content": "# 生日\n正文"}]:
        for method, url, data in [(c.post, ROOT+"/note", {**NOTE, **change}),
                                  (c.patch, path, dict(change, confirm_no_phi=True))]:
            assert method(url, headers=staff, json=data).json()["detail"]["code"] == "KB_PHI_DETECTED"
    assert c.get(path, headers=staff).json()["chunks"][0]["preview"] == safe


def test_web(monkeypatch):
    from app.breast_kb import parsers as p
    monkeypatch.setattr(p, "_resolve_public_ips", lambda *_: ["8.8.8.8"])

    def parse(encoding, data):
        headers = {"Content-Type": "text/html", "Content-Encoding": encoding}
        monkeypatch.setattr(p, "_request_once", lambda *_: (200, headers, data))
        return p.parse_url("https://example.org")

    hidden = "".join(f"<{tag}>secret</{tag}>" for tag in p.Page.hidden)
    html = ("<title>Report</title>"+hidden+"".join(
        f"<h{i}>Part <b>{i}</b></h{i}><p>Section {i}</p>" for i in range(1, 4))).encode()
    for encoding, compress in [("gzip", gzip.compress), ("x-gzip", gzip.compress), ("deflate", zlib.compress)]:
        result = parse(encoding, compress(html))
        assert result.title == "Report"
        assert result.blocks == [p.ParsedBlock(f"章节：Part {i}", f"Section {i}") for i in range(1, 4)]
    assert parse("identity", b"<p>12345678901234567890</p>").blocks[0].locator == "正文"
    # Malformed HTML heading + empty h1 + <br> inside heading
    malformed = parse("identity", b"<h1></h1><h1>Part<br>Two</h1><p>Body text long enough</p>")
    assert malformed.title == "Part Two" and malformed.blocks[0].text == "Body text long enough"
    unclosed = parse("identity", b"<h1>Title<p>Body text long enough</p>")
    assert unclosed.blocks[0] == p.ParsedBlock("章节：Title", "Body text long enough")
    mismatched = parse("identity", b"<h1>Title</h2><p>Body text long enough</p>")
    assert mismatched.blocks[0] == p.ParsedBlock("章节：Title", "Body text long enough")
    assert p.parse_file("empty_h.md", "# \n正文内容足够".encode()).blocks[0].locator == "正文"
    for encoding, body, status, code in [
        ("br", html, 422, "KB_URL_UNSUPPORTED_ENCODING"),
        ("gzip", gzip.compress(b"x"*(p.KB_MAX_FILE_BYTES+1)), 413, "KB_URL_TOO_LARGE"),
        ("gzip", gzip.compress(html)[:-1], 422, "KB_PARSE_FAILED"),
    ]:
        with pytest.raises(p.Problem) as err:
            parse(encoding, body)
        assert (err.value.status_code, err.value.code) == (status, code)


def test_missing_pdf(monkeypatch):
    from app.breast_kb import parsers as p
    monkeypatch.setattr(p.importlib.util, "find_spec", lambda _: None)
    with pytest.raises(p.Problem) as err:
        p.parse_file("sample.pdf", b"")
    assert (err.value.status_code, err.value.code) == (415, "KB_PDF_PARSER_MISSING")


def test_live_pdf():
    pytest.importorskip("pypdf", reason="Optional pypdf parser is not installed")
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    from app.breast_kb import parsers as p
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 200 Td (HER2\\fKi67) Tj ET")
    page[NameObject("/Contents")] = stream
    buf = io.BytesIO()
    writer.write(buf)
    parsed_text = p.parse_file("demo.pdf", buf.getvalue()).blocks[0].text
    assert "HER2" in parsed_text and "Ki67" in parsed_text


def test_update(case, monkeypatch):
    from app.breast_kb import store, contracts
    c, h, *_ = case
    staff = h["screener"]
    doc = c.post(ROOT+"/note", headers=staff, json=NOTE).json()
    path = ROOT+"/"+doc["id"]

    def patch(**fields):
        return c.patch(path, headers=staff, json=dict(fields, confirm_no_phi=True))

    for who in ("screener2", "patient"):
        assert c.patch(path, headers=h[who], json=NOTE).status_code == 403
    assert c.patch(ROOT+"/"+str(uuid4()), headers=staff, json=NOTE).status_code == 404
    assert patch().status_code == patch(title=None).status_code == 422
    assert c.patch(path, headers=staff, json={"title": "new"}).status_code == 422
    for change in [{"title": "新资料"}, {"tags": ["教学"]}]:
        before = store.corpus_version(["public"])
        assert patch(**change).status_code == 200
        assert before != store.corpus_version(["public"])
    assert c.post(ROOT+"/note", headers=staff, json=dict(NOTE, scope="clinical_staff")).status_code == 201
    assert patch(scope="clinical_staff").json()["detail"]["code"] == "KB_DUPLICATE"
    before = store.corpus_version(["public"])
    assert patch(content="# 章节\n"+NOTE["content"]).status_code == 200
    assert before != store.corpus_version(["public"])
    original = store.get_chunks(doc["id"])
    with monkeypatch.context() as m:
        m.setattr(contracts, "KB_MAX_TOTAL_CHUNKS", 2)
        assert patch(content="甲"*800).status_code == 409
    assert store.get_chunks(doc["id"]) == original
    r = patch(scope="clinical_staff", content="# 标题\n"+"甲"*800)
    assert r.status_code == 200 and r.json()["chunk_count"] == 2
    assert c.get(path, headers=h["patient"]).status_code == 404
    assert store.get_chunks(doc["id"])[0]["locator"] == "章节：标题"
    saved = store.get_document(doc["id"], ["clinical_staff"])
    assert (saved["char_count"], saved["byte_size"]) == (800, 2400)
    audits = c.get("/v1/audit", headers=h["admin"], params={"target_id": doc["id"]}).json()
    updates = [a for a in audits if a["action"] == "kb_doc_updated"]
    assert len(updates) == 4
    for audit in updates:
        assert audit["target_type"] == "kb_document"
        assert set(audit["detail"]) == {"scope", "source_type", "chunk_count", "content_sha256"}


def test_insights_and_filters(case, monkeypatch, tmp_path):
    c, h, *_ = case
    staff = h["clinician"]
    path = tmp_path/"agent_memory.db"
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(path))
    assert c.post(ROOT+"/note", headers=staff, json=NOTE).status_code == 201
    assert c.post(ROOT+"/file", headers=staff, json=dict(
        filename="demo.txt", content_base64=base64.b64encode(b"example").decode(), confirm_no_phi=True,
        tags=["随访%扩展"], scope="clinical_staff")).status_code == 201
    for params, count in [({"tag": "随访%"}, 1), ({"tag": "随访"}, 0), ({"source_type": "file"}, 1),
                          ({"tag": "随访%", "source_type": "file"}, 0)]:
        assert c.get(ROOT, headers=staff, params=params).json()["total"] == count
    url = "/v1/kb/insights"
    assert c.get(url, headers=h["patient"]).status_code == 403
    assert c.get(url, headers=staff).json()["missing_kb_total"] == 0
    assert not path.exists()
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE memory_feedback(signal TEXT,workspace_tab TEXT,note TEXT);
            INSERT INTO memory_feedback VALUES ('missing_kb','a','secret'),('missing_kb','a','secret'),
                ('missing_kb','b','secret'),('other','b','secret');
        """)
    result = c.get(url, headers=h["screener"]).json()
    assert result == dict(total=2, by_scope={"public": 1, "clinical_staff": 1},
                          by_source={"file": 1, "note": 1, "url": 0},
                          top_tags=[{"tag": "随访%", "count": 1}, {"tag": "随访%扩展", "count": 1}],
                          missing_kb_total=3, missing_kb_by_tab=[
                              {"workspace_tab": "a", "count": 2}, {"workspace_tab": "b", "count": 1}])
    path.write_bytes(b"corrupt")
    assert c.get(url, headers=staff).json()["missing_kb_by_tab"] == []
