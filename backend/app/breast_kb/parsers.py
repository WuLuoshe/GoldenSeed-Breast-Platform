import http.client
import importlib.util
import ipaddress
import re
import socket
import ssl
import time
import threading
import zipfile
import zlib
from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit, urljoin, quote
from xml.etree import ElementTree as ET

from ..domain import Problem, fail
from .phi_guard import scan_kb_phi, scan_url_phi
from .contracts import KB_MAX_FILE_BYTES, KB_MAX_TEXT_CHARS


@dataclass
class ParsedBlock:
    locator: str
    text: str


@dataclass
class ParsedDocument:
    title: str
    blocks: list[ParsedBlock]
    source_url: str | None = None
    filename: str | None = None
    media_type: str | None = None


def clean(text):
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", text):
        fail(422, "KB_PARSE_FAILED", "资料含控制字符")
    return re.sub(r"\n(?:[ \t]*\n){2,}", "\n\n", text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")).strip()


def decode(data, charset=None, web=False):
    if charset and not re.fullmatch(r"(?i:utf-?8(?:-sig)?|utf-?16(?:le|be)?|gb18030|gbk|gb2312|big5|iso-8859-1|windows-1252|ascii)", charset):
        charset = None
    for encoding in (charset, "utf-8-sig", "utf-8", "gb18030"):
        if encoding:
            try:
                return data.decode(encoding)
            except (UnicodeError, LookupError, ValueError):
                continue
    if web:
        return data.decode("gb18030", "replace")
    fail(422, "KB_UNSUPPORTED_ENCODING", "请使用 UTF-8 或 GB18030")


def sections(lines):
    locator, body, blocks = "正文", [], []
    for heading, line in lines:
        if heading:
            heading_text = line.strip()
            if not heading_text:
                continue
            if text := clean("\n".join(body)):
                blocks.append(ParsedBlock(locator, text))
            locator, body = ("章节："+heading_text)[:120], []
        else:
            body.append(line)
    if text := clean("\n".join(body)):
        blocks.append(ParsedBlock(locator, text))
    return blocks


def _link_text(line):
    parts = []
    start = cursor = 0
    while (left := line.find("[", cursor)) >= 0:
        right = line.find("]", left + 1)
        if right < 0:
            break
        cursor = right + 1
        if not line.startswith("(", cursor):
            continue
        # A destination can contain balanced or backslash-escaped parentheses.
        end, depth = cursor + 1, 1
        while end < len(line):
            if line[end] == "\\":
                end += 2
                continue
            if line[end] == "(":
                depth += 1
            elif line[end] == ")":
                depth -= 1
                if not depth:
                    break
            end += 1
        if depth:
            break
        prefix = left - 1 if left > start and line[left - 1] == "!" else left
        parts.extend((line[start:prefix], line[left + 1:right]))
        start = cursor = end + 1
    return "".join(parts) + line[start:]


def markdown(text):
    for line in clean(text).splitlines():
        if line.strip().startswith((chr(96)*3, "~~~")):
            continue
        heading = re.match(r"^#{1,6}\s+", line)
        line = _link_text(line[heading.end():] if heading else line)
        yield bool(heading), re.sub(r"\*+|__|~~|\x60", "", line)


def parse_note(title, content):
    return ParsedDocument(title, sections(markdown(content)), media_type="text/markdown")


def docx(data):
    with zipfile.ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if (len(entries) > 1000 or sum(e.file_size for e in entries) > 20*1024**2 or
                any(e.file_size > 200*e.compress_size for e in entries)):
            fail(413, "KB_ZIP_BOMB", "压缩文件超过限制")
        if any(e.flag_bits & 1 for e in entries):
            fail(422, "KB_PARSE_FAILED", "不支持加密文档")
        with archive.open("word/document.xml") as member:
            xml = member.read(10*1024**2+1)
        if len(xml) > 10*1024**2:
            fail(413, "KB_ZIP_BOMB", "文档正文超过限制")
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml or b"\x00" in xml:
        fail(422, "KB_PARSE_FAILED", "不支持该 XML 格式")
    root = ET.fromstring(xml)
    lines = []
    length = 0
    for para in root.iterfind(".//{*}p"):
        if len(lines) >= 5000:
            fail(413, "KB_CONTENT_TOO_LARGE", "段落过多")
        style = para.find("./{*}pPr/{*}pStyle")
        heading = style is not None and any(v.startswith(("Heading", "标题")) for v in style.attrib.values())
        parts = []
        pending = list(reversed(para))
        while pending:
            el = pending.pop()
            tag = el.tag.split("}")[-1]
            if tag == "p":
                continue  # Nested paragraphs are processed separately.
            pending.extend(reversed(el))
            if tag in ("t", "tab", "br"):
                part = (el.text or "") if tag == "t" else ("\t" if tag == "tab" else "\n")
                length += len(part)
                if length > KB_MAX_TEXT_CHARS:
                    fail(413, "KB_CONTENT_TOO_LARGE", "正文过长")
                parts.append(part)
        lines.append((heading, "".join(parts)))
    return sections(lines)


def pdf(data):
    if not importlib.util.find_spec("pypdf"):
        fail(415, "KB_PDF_PARSER_MISSING", "PDF 解析组件未安装，请上传 DOCX/MD/TXT 或粘贴文本")
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(data))
    if reader.is_encrypted:
        fail(422, "KB_PDF_ENCRYPTED", "不支持加密 PDF")
    if len(reader.pages) > 200:
        fail(413, "KB_CONTENT_TOO_LARGE", "页数过多")
    blocks, length = [], 0
    for n, page in enumerate(reader.pages, 1):
        raw_text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]+", " ", page.extract_text() or "")
        text = clean(raw_text)
        length += len(text)
        if length > KB_MAX_TEXT_CHARS:
            fail(413, "KB_CONTENT_TOO_LARGE", "正文过长")
        blocks.append(ParsedBlock(f"第 {n} 页", text))
    return blocks


def parse_file(filename, data):
    name = Path(filename.replace("\\", "/")).name
    if not name or not name.isprintable():
        fail(422, "KB_PARSE_FAILED", "文件名无效")
    if len(data) > KB_MAX_FILE_BYTES:
        fail(413, "KB_FILE_TOO_LARGE", "文件过大")
    ext = Path(name).suffix.lower()
    try:
        if ext in (".md", ".markdown"):
            blocks, media = sections(markdown(decode(data))), "text/markdown"
        elif ext == ".txt":
            blocks, media = [ParsedBlock("正文", clean(decode(data)))], "text/plain"
        elif ext == ".docx":
            blocks, media = docx(data), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif ext == ".pdf":
            blocks, media = pdf(data), "application/pdf"
        else:
            fail(415, "KB_UNSUPPORTED_FILE", "不支持此文件格式")
    except Problem:
        raise
    except Exception:
        fail(422, "KB_PARSE_FAILED", "文件解析失败")
    if sum(len(b.text) for b in blocks) > KB_MAX_TEXT_CHARS:
        fail(413, "KB_CONTENT_TOO_LARGE", "正文过长")
    if not any(b.text for b in blocks):
        fail(422, "KB_EMPTY_CONTENT", "资料正文为空")
    return ParsedDocument(Path(name).stem[:120] or "未命名资料", blocks, filename=name, media_type=media)


def safe_source_url(url):
    if url:
        try:
            _validate_url(url)
            return url
        except Problem:
            return None


def _validate_url(url):
    try:
        u = urlsplit(url)
        host = (u.hostname or "").encode("idna").decode().lower().rstrip(".")
        port = u.port
    except (ValueError, UnicodeError):
        fail(422, "KB_URL_INVALID", "网址无效")
    if (not host or len(url) > 2048 or "#" in url or "\\" in url or not url.isprintable()
            or any(c.isspace() for c in url)):
        fail(422, "KB_URL_INVALID", "网址无效")
    expected = {"http": 80, "https": 443}.get(u.scheme)
    if (not expected or u.username is not None or port not in (None, expected) or "%" in host
            or host == "localhost" or host.endswith((".localhost", ".local", ".internal"))):
        fail(400, "KB_URL_BLOCKED", "仅允许公开网页")
    scan_kb_phi(host)
    scan_url_phi(url)
    scan_url_phi(u.path)
    scan_url_phi(u.query)
    return u, host, expected


def _resolve_public_ips(host, port):
    ips = []
    for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(info[4][0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if (not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified or getattr(ip, "scope_id", None)):
            fail(400, "KB_URL_BLOCKED", "仅允许公开网页")
        ips.append(str(ip))
    if not ips:
        fail(422, "KB_URL_UNREACHABLE", "网页不可达")
    return ips


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


REDIRECTS = {301, 302, 303, 307, 308}


def _request_once(u, host, port, ip, deadline):
    conn = http.client.HTTPConnection(host, port, timeout=remaining(deadline))
    timer = sock = None
    try:
        conn.sock = socket.create_connection((ip, port), timeout=remaining(deadline))
        # Only the raw TCP socket supports dup. Keep it for deadline cancellation.
        sock = conn.sock.dup()

        def abort():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(remaining(deadline), abort)
        timer.start()
        if u.scheme == "https":
            conn.sock = ssl.create_default_context().wrap_socket(conn.sock, server_hostname=host)
        conn.sock.settimeout(remaining(deadline))
        path = quote(u.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if u.query:
            path += "?" + quote(u.query, safe="/?%:@!$&'()*+,;=-._~")
        conn.putrequest("GET", path, skip_accept_encoding=True)
        conn.putheader("Accept", "text/html,application/xhtml+xml,text/plain")
        conn.putheader("Accept-Encoding", "gzip, deflate, identity")
        conn.putheader("User-Agent", "BreastKB/1")
        conn.putheader("Connection", "close")
        conn.endheaders()
        with conn.getresponse() as response:
            headers = response.headers
            if response.status in REDIRECTS or not 200 <= response.status < 300:
                return response.status, headers, b""
            declared = 0 if response.chunked else int(headers.get("Content-Length", "0"))
            if declared > KB_MAX_FILE_BYTES:
                fail(413, "KB_URL_TOO_LARGE", "网页过大")
            raw = response.read(KB_MAX_FILE_BYTES+1)
            if len(raw) < declared:
                fail(422, "KB_URL_FETCH_FAILED", "网页响应不完整")
            return response.status, headers, raw
    finally:
        if timer:
            timer.cancel()
        if sock is not None:
            sock.close()
        conn.close()


class Page(HTMLParser):
    hidden = {"script", "style", "noscript", "svg", "template", "iframe", "object"}
    breaks = {"p", "br", "div", "li", "section", "article", "tr", "td", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.skip = []
        self.body, self.title, self.heading = [], [], []
        self.capture = None
        self.lines = []
        self.current_heading = []

    def flush_body(self):
        text = re.sub(r"[^\S\n]+", " ", "".join(self.body))
        self.lines.append((False, text))
        self.body.clear()

    def flush_heading(self, tag=None):
        if not self.capture or self.capture == "title":
            return
        heading = clean(" ".join("".join(self.current_heading).split()))
        if heading:
            if self.capture == "h1" and not self.heading:
                self.heading.append(heading)
            self.lines.append((True, heading))
        self.current_heading.clear()
        self.capture = None

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skip.append(tag)
        if self.skip:
            return
        if self.capture in ("h1", "h2", "h3"):
            if tag == "br":
                self.current_heading.append(" ")
                return
            if tag in self.breaks:
                self.flush_heading()
        if tag in self.breaks:
            self.body.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.flush_body()
            self.current_heading.clear()
            self.capture = tag
        elif tag == "title":
            self.capture = tag

    def handle_endtag(self, tag):
        if self.skip:
            if self.skip[-1] == tag:
                self.skip.pop()
            return
        if self.capture == tag:
            if tag != "title":
                self.flush_heading(tag)
            else:
                self.capture = None
        elif self.capture in ("h1", "h2", "h3") and tag in ("h1", "h2", "h3"):
            self.flush_heading(tag)
        if tag in self.breaks:
            self.body.append("\n")

    def handle_data(self, data):
        if self.skip:
            return
        if self.capture == "title":
            self.title.append(data)
            return
        if self.capture:
            self.current_heading.append(data)
        else:
            self.body.append(data)


def _decompress(body, encoding):
    if encoding == "identity":
        return body
    if encoding in ("gzip", "x-gzip"):
        formats = (16 + zlib.MAX_WBITS,)
    elif encoding == "deflate":
        formats = (zlib.MAX_WBITS, -zlib.MAX_WBITS)
    else:
        fail(422, "KB_URL_UNSUPPORTED_ENCODING", "不支持该网页压缩格式")
    for bits in formats:
        decoder = zlib.decompressobj(bits)
        try:
            result = decoder.decompress(body, KB_MAX_FILE_BYTES + 1)
        except zlib.error:
            continue
        if len(result) > KB_MAX_FILE_BYTES:
            fail(413, "KB_URL_TOO_LARGE", "网页过大")
        if decoder.eof and not decoder.unused_data:
            return result
        break
    fail(422, "KB_PARSE_FAILED", "网页压缩数据无效")


def parse_url(url, title=None):
    try:
        deadline = time.monotonic()+6
        for hop in range(4):
            u, host, port = _validate_url(url)
            ip = _resolve_public_ips(host, port)[0]
            remaining(deadline)
            status, headers, body = _request_once(u, host, port, ip, deadline)
            remaining(deadline)
            if status in REDIRECTS and headers.get("Location"):
                if hop == 3:
                    fail(422, "KB_URL_TOO_MANY_REDIRECTS", "重定向次数过多")
                url = urljoin(url, headers["Location"])
                continue
            if not 200 <= status < 300:
                fail(422, "KB_URL_FETCH_FAILED", "网页请求失败")
            break
    except TimeoutError:
        fail(504, "KB_URL_TIMEOUT", "网页请求超时")
    except (OSError, ValueError, http.client.HTTPException):
        if time.monotonic() >= deadline:
            fail(504, "KB_URL_TIMEOUT", "网页请求超时")
        fail(422, "KB_URL_UNREACHABLE", "网页不可达")
    if len(body) > KB_MAX_FILE_BYTES:
        fail(413, "KB_URL_TOO_LARGE", "网页过大")
    content_type = headers.get("Content-Type", "")
    media = content_type.split(";")[0].strip().lower()
    if media not in ("text/plain", "text/html", "application/xhtml+xml"):
        fail(415, "KB_URL_UNSUPPORTED_TYPE", "仅支持网页和纯文本")
    body = _decompress(body, headers.get("Content-Encoding", "identity").strip().lower())
    charset = re.search(r'charset\s*=\s*["\x27]?([\w.-]+)', content_type, re.I)
    text = decode(body, charset.group(1) if charset else None, web=True)
    if media != "text/plain":
        page = Page()
        page.feed(text)
        page.close()
        page.flush_body()
        blocks = sections(page.lines)
        title = title or "".join(page.title).strip() or "".join(page.heading).strip()
    else:
        blocks = [ParsedBlock("正文", clean(re.sub(r"[^\S\n]+", " ", text)))]
    text = "\n".join(block.text for block in blocks)
    if len(text) < 20:
        fail(422, "KB_EMPTY_CONTENT", "网页正文不足")
    if len(text) > KB_MAX_TEXT_CHARS:
        fail(413, "KB_CONTENT_TOO_LARGE", "网页正文过长")
    return ParsedDocument(clean(title or host)[:120], blocks, url, media_type=media)
