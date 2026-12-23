import base64
import importlib.util
import io
import zipfile

import pytest

from test_system import system
from test_breast_agent import case

ROOT = "/v1/kb/documents"
NOTE = dict(title="演示标题", content="复查计划", confirm_no_phi=True, tags=["随访%"])


@pytest.fixture(autouse=True)
def isolated(case, monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT_KB_PATH", str(tmp_path/"kb.db"))
    monkeypatch.delenv("AGENT_KB_DISABLED", raising=False)


def test_storage_and_audit(case, tmp_path, monkeypatch):
    from app.breast_kb import store, contracts
    c, h, _, _, db = case
    assert not (tmp_path/"kb.db").exists()
    assert db.execute("select version_num from alembic_version").fetchone() == ("0010",)
    assert not db.execute("select name from sqlite_master where name like 'kb_%'").fetchall()
    response = c.post(ROOT+"/note", headers=h["screener"], json=NOTE)
    assert response.status_code == 201, response.text
    doc = response.json()
    assert doc["can_delete"] and "chunks" not in doc
    with store.connection() as conn:
        for key, value in [("journal_mode", "wal"), ("busy_timeout", 5000), ("user_version", 1), ("foreign_keys", 1)]:
            assert conn.execute("PRAGMA "+key).fetchone()[0] == value
    assert c.post(ROOT+"/note", headers=h["admin"], json=NOTE).json()["detail"]["code"] == "KB_DUPLICATE"
    assert c.get(ROOT, headers=h["admin"], params={"q": "随访%"}).json()["total"] == 1
    path = ROOT+"/"+doc["id"]
    assert c.get(path, headers=h["patient"]).json()["chunks"][0]["preview"] == NOTE["content"]
    for who, status in [("patient", 403), ("screener2", 403), ("screener", 200)]:
        assert c.request("DELETE", path, headers=h[who], json={"confirm_no_phi": True}).status_code == status
    assert store.count_chunks() == 0
    audits = c.get("/v1/audit", headers=h["admin"], params={"target_id": doc["id"]}).json()
    details = {r["action"]: set(r["detail"]) for r in audits if r["target_type"] == "kb_document"}
    assert details["kb_doc_deleted"] == {"scope", "source_type", "chunk_count"}
    assert details["kb_doc_added"] == details["kb_doc_deleted"] | {"content_sha256"}
    assert c.post(ROOT+"/note", headers=h["admin"], json=NOTE).status_code == 201
    for cap in ["KB_MAX_DOCS", "KB_MAX_TOTAL_CHUNKS", "KB_MAX_CHUNKS_PER_DOC"]:
        with monkeypatch.context() as m:
            m.setattr(contracts, cap, 0)
            assert c.post(ROOT+"/note", headers=h["admin"], json=dict(NOTE, content="其他")).status_code == (
                413 if cap.endswith("PER_DOC") else 409)
    monkeypatch.setenv("AGENT_KB_PATH", str(tmp_path/"other.db"))
    assert store.count_chunks() == 0


def test_seed_and_scopes(case):
    from scripts.seed_kb_demo import seed
    c, h, *_ = case
    assert seed(c, h["clinician"]) == 12
    assert seed(c, h["clinician"]) == 0
    docs = c.get(ROOT, headers=h["admin"]).json()["items"]
    private = next(d for d in docs if d["scope"] == "clinical_staff" and d["title"] == "病理复核流程")
    patient = h["patient"]
    assert c.get(ROOT, headers=patient).json()["total"] == 7
    assert c.get(ROOT+"/"+private["id"], headers=patient).status_code == 404
    assert c.get(ROOT+"?scope=clinical_staff", headers=patient).status_code == 403
    body = {"query": "病理复核", "scopes": ["clinical_staff"]}
    result = c.post("/v1/kb/search", headers=patient, json=body).json()
    assert result["scope_filter"] == ["public"]
    assert all(hit["scope"] == "public" for hit in result["results"])
    assert private["id"] not in {hit["doc_id"] for hit in result["results"]}
    assert c.post("/v1/kb/search", headers=h["admin"], json=body).json()["results"][0]["doc_id"] == private["id"]
    for endpoint in ("file", "url", "note"):
        assert c.post(ROOT+"/"+endpoint, headers=patient, json=NOTE).status_code == 403
    for value in [False, 1, None]:
        assert c.post(ROOT+"/note", headers=h["admin"], json=dict(NOTE, confirm_no_phi=value)).status_code == 422
    assert c.delete(ROOT+"/"+private["id"], headers=h["admin"]).status_code == 422
    assert c.request("DELETE", ROOT+"/"+private["id"], headers=h["admin"], json={"confirm_no_phi": True}).status_code == 200


def test_limits(case):
    c, h, *_ = case
    def upload(data):
        return c.post(ROOT+"/file", headers=h["admin"], json=dict(filename="a.txt", content_base64=data, confirm_no_phi=True))
    assert upload("!!!!").json()["detail"]["code"] == "KB_INVALID_BASE64"
    assert upload(base64.b64encode(b"a"*1048576).decode()).json()["detail"]["code"] == "KB_CONTENT_TOO_LARGE"
    for data in [base64.b64encode(b"a"*2097153).decode(), "a"*3145728]:
        response = upload(data)
        assert response.status_code == 413 and response.json()["detail"]["code"] == "KB_FILE_TOO_LARGE"
    assert c.post(ROOT+"/note", headers=h["admin"], json=dict(NOTE, content="a"*1048576)).status_code == 413


def archive(xml, count=0):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", xml)
        for i in range(count):
            z.writestr(str(i), "")
    return buf.getvalue()


def test_parsers():
    from app.breast_kb.parsers import parse_file, Problem
    assert parse_file("a.txt", "康复".encode("gb18030")).blocks[0].text == "康复"
    assert parse_file("a.md", "# 标题\n**正文**".encode()).blocks[0].locator == "章节：标题"
    xml = """<w:document xmlns:w="urn:w"><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:t>标题</w:t></w:p>
    <w:p><w:t>正文</w:t></w:p><w:tbl><w:p><w:t>表格</w:t></w:p></w:tbl></w:document>"""
    block = parse_file("a.docx", archive(xml)).blocks[0]
    assert (block.locator, block.text) == ("章节：标题", "正文\n表格")
    for data, code in [(archive("a"*100000), 413), (archive("x", 1000), 413), (archive("<x"), 422), (b"bad", 422)]:
        with pytest.raises(Problem) as exc:
            parse_file("a.docx", data)
        assert exc.value.status_code == code
    if not importlib.util.find_spec("pypdf"):
        with pytest.raises(Problem) as exc:
            parse_file("a.pdf", b"bad")
        assert exc.value.code == "KB_PDF_PARSER_MISSING" and exc.value.status_code == 415


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "10.0.0.1", "169.254.169.254", "[::1]", "[fc00::1]",
                                  "0.0.0.0", "a@host", "host:81", "a.internal", "a.local", "[::ffff:127.0.0.1]"])
def test_blocked(host):
    from app.breast_kb.parsers import parse_url, Problem
    with pytest.raises(Problem) as exc:
        parse_url("http://"+host)
    assert exc.value.code == "KB_URL_BLOCKED"


def test_url(monkeypatch):
    from app.breast_kb import parsers as p
    url = "https://example.org"
    original = p._resolve_public_ips
    monkeypatch.setattr(p, "_resolve_public_ips", lambda host, port: ["8.8.8.8"] if host == "example.org" else original(host, port))
    html = b"<title>Test</title><script>hidden</script><style>bad</style><p>12345678901234567890</p>"
    monkeypatch.setattr(p, "_request_once", lambda *args: (200, {"Content-Type": "text/html"}, html))
    result = p.parse_url(url)
    assert result.title == "Test" and result.blocks[0].text == "12345678901234567890"
    for status, headers, body, code in [
        (302, {"Location": "http://127.0.0.1"}, b"", "KB_URL_BLOCKED"),
        (301, {"Location": "/again"}, b"", "KB_URL_TOO_MANY_REDIRECTS"),
        (200, {"Content-Type": "image/png"}, b"", "KB_URL_UNSUPPORTED_TYPE"),
        (200, {"Content-Type": "text/plain"}, b"a"*2097153, "KB_URL_TOO_LARGE"),
        (200, {"Content-Type": "text/html"}, b"", "KB_EMPTY_CONTENT"),
    ]:
        monkeypatch.setattr(p, "_request_once", lambda *args: (status, headers, body))
        with pytest.raises(p.Problem) as exc:
            p.parse_url(url)
        assert exc.value.code == code
    def timeout(*args):
        raise TimeoutError
    monkeypatch.setattr(p, "_request_once", timeout)
    with pytest.raises(p.Problem) as exc:
        p.parse_url(url)
    assert exc.value.code == "KB_URL_TIMEOUT"


def test_chunk_search(case):
    from app.breast_kb.parsers import ParsedBlock
    from app.breast_kb.retriever import chunk_blocks
    chunks = chunk_blocks([ParsedBlock("A", "甲"*800), ParsedBlock("B", "乙")])
    assert [len(ch.text) for ch in chunks] == [450, 410, 1]
    assert chunks[1].char_start == 390 and chunks[2].locator == "B"
    c, h, *_ = case
    for title, content in [("随访 HER2", "资料"*220), ("其他", "病理")]:
        assert c.post(ROOT+"/note", headers=h["admin"], json=dict(NOTE, title=title, content=content)).status_code == 201
    for query in ["随访", "her2"]:
        def search():
            return c.post("/v1/kb/search", headers=h["patient"], json={"query": query}).json()["results"]
        hits = search()
        assert hits == search() and hits[0]["title"] == "随访 HER2" and len(hits[0]["snippet"]) <= 360


def test_upload_url_and_file(case, monkeypatch):
    from app.breast_kb import parsers
    c, h, *_ = case
    title = "网页演示"
    url = "https://example.org/doc"
    html = f"<title>{title}</title><p>随访准备资料</p>".encode()*5
    monkeypatch.setattr(parsers, "_resolve_public_ips", lambda *args: ["8.8.8.8"])
    monkeypatch.setattr(parsers, "_request_once", lambda *args: (200, {"Content-Type": "text/html"}, html))
    response = c.post(ROOT+"/url", headers=h["screener"], json=dict(url=url, confirm_no_phi=True))
    assert response.status_code == 201 and response.json()["source_url"] == url
    data = base64.b64encode("# 随访\n资料整理".encode()).decode()
    response = c.post(ROOT+"/file", headers=h["admin"], json=dict(
        filename="随访.md", content_base64=data, confirm_no_phi=True, scope="clinical_staff"))
    assert response.status_code == 201 and response.json()["title"] == "随访"
    assert c.get(ROOT+"/"+response.json()["id"], headers=h["clinician"]).json()["chunks"][0]["locator"] == "章节：随访"
    assert c.post(ROOT+"/note", headers=h["admin"], json=dict(NOTE, content="  ")).json()["detail"]["code"] == "KB_EMPTY_CONTENT"


def test_dns_mixed_addresses(monkeypatch):
    from app.breast_kb import parsers as p
    monkeypatch.setattr(p.socket, "getaddrinfo", lambda *args, **kwargs: [
        (2, 1, 6, "", ("8.8.8.8", 80)), (2, 1, 6, "", ("192.168.1.1", 80))])
    with pytest.raises(p.Problem) as exc:
        p.parse_url("http://example.org")
    assert exc.value.code == "KB_URL_BLOCKED"
