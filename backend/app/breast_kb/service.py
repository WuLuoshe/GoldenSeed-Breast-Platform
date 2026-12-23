import asyncio
import base64
from collections import Counter
import hashlib
import logging
import os
import sqlite3
import unicodedata
from urllib.parse import unquote

from .phi_guard import scan_kb_phi
from ..db import engine, now, uid
from ..domain import fail, record
from . import contracts as C, parsers, retriever, store


def disabled():
    return os.getenv("AGENT_KB_DISABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def require_enabled():
    if disabled():
        fail(503, "KB_DISABLED", "知识库已停用")


def allowed_scopes(actor):
    return ["public"] if actor.role == "patient" else ["public", "clinical_staff"]


def scopes_for(actor, scopes):
    allowed = allowed_scopes(actor)
    if actor.role == "patient" or scopes is None:
        return allowed
    return [s for s in allowed if s in scopes]


def can_delete(actor, doc):
    return actor.role in ("clinician", "admin") or (actor.role == "screener" and actor.id == doc["created_by"])


async def status_for(actor):
    from ..breast_agent.llm import kb_config
    if disabled():
        return False, None, False
    try:
        return True, await asyncio.to_thread(store.count_documents, allowed_scopes(actor)), bool(kb_config())
    except (sqlite3.Error, OSError):
        return False, None, bool(kb_config())


def output(actor, doc):
    fields = {k: doc[k] for k in C.KbDocumentOut.model_fields if k in doc}
    fields["source_url"] = parsers.safe_source_url(doc["source_url"])
    return C.KbDocumentOut(**fields, can_delete=can_delete(actor, doc))


async def audit(actor, action, doc):
    metadata = {k: doc[k] for k in ("scope", "source_type", "chunk_count")}
    if action in ("kb_doc_added", "kb_doc_updated"):
        metadata["content_sha256"] = doc["content_sha256"]
    try:
        async with engine.begin() as conn:
            await record(conn, actor, action, "kb_document", doc["id"], **metadata)
    except Exception as exc:
        logging.getLogger(__name__).error("KB audit failed: %s", type(exc).__name__)


def prepare_content(parsed):
    for block in parsed.blocks:
        scan_kb_phi(block.locator)
        scan_kb_phi(block.text)
    text = "\n".join(b.text for b in parsed.blocks)
    if len(text) > C.KB_MAX_TEXT_CHARS:
        fail(413, "KB_CONTENT_TOO_LARGE", "资料过长")
    if sum(bool(b.text.strip()) for b in parsed.blocks) > C.KB_MAX_CHUNKS_PER_DOC:
        fail(413, "KB_CONTENT_TOO_LARGE", "资料分段过多")
    chunks = retriever.chunk_blocks(parsed.blocks)
    if not chunks:
        fail(422, "KB_EMPTY_CONTENT", "资料正文为空")
    if len(chunks) > C.KB_MAX_CHUNKS_PER_DOC:
        fail(413, "KB_CONTENT_TOO_LARGE", "资料分段过多")
    digest = hashlib.sha256(unicodedata.normalize("NFKC", text).encode()).hexdigest()
    return text, chunks, digest


def save(actor, data, parsed, kind, byte_size):
    url_check = unquote(parsed.source_url) if parsed.source_url else ""
    for field in (data.title or parsed.title, parsed.filename or "", url_check, *data.tags):
        scan_kb_phi(field)
    if kind == "note":
        scan_kb_phi(data.content)
    text, chunks, digest = prepare_content(parsed)
    doc = dict(id=uid(), scope=data.scope, title=data.title or parsed.title, source_type=kind,
               filename=parsed.filename, media_type=parsed.media_type, source_url=parsed.source_url,
               content_sha256=digest, byte_size=byte_size or len(text.encode()), char_count=len(text),
               chunk_count=len(chunks), tags=data.tags, created_by=actor.id, created_by_role=actor.role,
               created_at=now().isoformat())
    store.insert_document(doc, chunks)
    return doc


def parse_upload(data):
    try:
        raw = base64.b64decode(data.content_base64, validate=True)
    except ValueError:
        fail(422, "KB_INVALID_BASE64", "无效的文件编码")
    return parsers.parse_file(data.filename, raw), len(raw)


async def ingest(actor, data):
    require_enabled()
    if actor.role not in ("admin", "clinician", "screener"):
        fail(403, "KB_FORBIDDEN", "无权添加资料")
    size = None
    if isinstance(data, C.KbFileIn):
        kind = "file"
        parsed, size = await asyncio.to_thread(parse_upload, data)
    elif isinstance(data, C.KbUrlIn):
        kind = "url"
        try:
            parsed = await asyncio.wait_for(asyncio.to_thread(parsers.parse_url, data.url, data.title), 6)
        except asyncio.TimeoutError:
            fail(504, "KB_URL_TIMEOUT", "网页请求超时")
    else:
        kind = "note"
        parsed = await asyncio.to_thread(parsers.parse_note, data.title, data.content)
    doc = await asyncio.to_thread(save, actor, data, parsed, kind, size)
    await audit(actor, "kb_doc_added", doc)
    return output(actor, doc)


def insights():
    docs, total = store.list_documents(["public", "clinical_staff"], limit=-1)
    tags = Counter(tag for doc in docs for tag in set(doc["tags"]))
    tabs = store.missing_kb_counts()
    return C.KbInsightsOut(
        total=total,
        by_scope={s: sum(d["scope"] == s for d in docs) for s in ("public", "clinical_staff")},
        by_source={s: sum(d["source_type"] == s for d in docs) for s in ("note", "file", "url")},
        top_tags=[C.KbTagCount(tag=t, count=tags[t]) for t in sorted(tags, key=lambda t: (-tags[t], t))[:10]],
        missing_kb_total=sum(row["count"] for row in tabs), missing_kb_by_tab=tabs)


async def update(actor, doc_id, data):
    def prepare(doc):
        if not can_delete(actor, doc):
            fail(403, "KB_FORBIDDEN", "无权修改该资料")
        doc.update(data.model_dump(exclude_unset=True, exclude={"confirm_no_phi", "content"}))
        for field in (doc["title"], *doc["tags"]):
            scan_kb_phi(field)
        if data.content is not None:
            scan_kb_phi(data.content)
            text, chunks, digest = prepare_content(parsers.parse_note(doc["title"], data.content))
            doc.update(content_sha256=digest, byte_size=len(text.encode()), char_count=len(text),
                       chunk_count=len(chunks))
            return chunks

    doc = await asyncio.to_thread(store.update_document, doc_id, prepare)
    await audit(actor, "kb_doc_updated", doc)
    return output(actor, doc)


def listing(actor, scope, q, limit, offset, tag=None, source_type=None):
    if scope and scope not in allowed_scopes(actor):
        fail(403, "KB_SCOPE_FORBIDDEN", "无权查看该范围")
    docs, total = store.list_documents([scope] if scope else allowed_scopes(actor), q, limit, offset, tag, source_type)
    return C.KbDocumentListOut(items=[output(actor, d) for d in docs], total=total)


def document(actor, doc_id):
    doc = store.get_document(doc_id, allowed_scopes(actor))
    if not doc:
        fail(404, "NOT_FOUND", "资料不存在")
    return doc


def detail(actor, doc_id):
    result = output(actor, document(actor, doc_id))
    result.chunks = [C.KbChunkPreview(chunk_id=c["id"], ordinal=c["ordinal"], locator=c["locator"],
                                     preview=c["text"][:500], char_count=len(c["text"]))
                     for c in store.get_chunks(doc_id)]
    return result


async def delete(actor, doc_id):
    doc = await asyncio.to_thread(document, actor, doc_id)
    if not can_delete(actor, doc):
        fail(403, "KB_FORBIDDEN", "无权删除该资料")
    if not await asyncio.to_thread(store.delete_document, doc_id):
        fail(404, "NOT_FOUND", "资料不存在")
    await audit(actor, "kb_doc_deleted", doc)
    return C.KbDeleteOut(deleted=True, doc_id=doc_id)


def _cached_search(scopes, query, limit, query_mode):
    from ..breast_agent import cache

    path = str(store.db_path())
    scopes = store._canonical_scopes(scopes)
    mode = os.getenv("AGENT_KB_RETRIEVER_MODE", "enhanced")
    version = store.corpus_version(scopes)
    key = cache.kb_key(path, scopes, version, query_mode, query, limit, mode)
    cached = cache.cache_get(key)
    if cached is not None:
        return cached
    basic = mode == "basic"
    index = None if basic else retriever.get_cached_index((path, scopes, version))
    if index is None:
        version, chunks = store.corpus_snapshot(scopes)
        key = cache.kb_key(path, scopes, version, query_mode, query, limit, mode)
        if not basic:
            index = retriever.put_cached_index((path, scopes, version), retriever.build_index(chunks))
    hits = (retriever.hybrid_search(chunks, query, limit) if basic else
            retriever.enhanced_search_indexed(index, query, limit))
    if hits and version == store.corpus_version(scopes):
        cache.cache_set(key, hits)
    return hits


async def search_hits(actor, query, limit=5, scopes=None, use_cache=False, query_mode="kb"):
    require_enabled()
    resolved = scopes_for(actor, scopes)
    if use_cache and os.getenv("AGENT_CACHE_ENABLED", "1") == "1":
        return await asyncio.to_thread(_cached_search, resolved, query, limit, query_mode)
    chunks = await asyncio.to_thread(store.all_chunks, resolved)
    return await asyncio.to_thread(retriever.hybrid_search, chunks, query, limit)


async def search_documents(actor, data):
    hits = await search_hits(actor, data.query, data.limit, data.scopes)
    return C.KbSearchOut(query=data.query, scope_filter=scopes_for(actor, data.scopes), results=hits, total=len(hits))
