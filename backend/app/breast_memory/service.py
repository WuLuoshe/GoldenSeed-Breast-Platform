import asyncio
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from uuid import UUID, uuid4

from ..breast_agent.guardrails import JARGON, UNSAFE, compact
from ..domain import Problem, fail
from . import guard, hindsight, specialty, store

PUBLIC = "public_education"
DB_ERRORS = (OSError, sqlite3.Error, ValueError, RuntimeError)


def banks(actor):
    if actor.role == "patient":
        return [PUBLIC], []
    if actor.role not in ("screener", "clinician", "admin"):
        fail(403, "MEMORY_FORBIDDEN", "Access denied")
    own = [f"playbook:{actor.role}", "shared_clinical_playbook", f"actor:{actor.role}:{actor.id}"]
    read = [PUBLIC, *own]
    return read, read if actor.role == "admin" else own


def authorize(requested, allowed):
    if not allowed or not set(requested).issubset(allowed):
        fail(403, "MEMORY_FORBIDDEN", "Access denied")


def enabled():
    return os.getenv("AGENT_MEMORY_ENABLED", "1").lower() not in ("0", "false", "off", "no")


def status(actor):
    read, write = banks(actor)
    ready = enabled()
    if ready:
        try:
            with store.connection(initialize=True) as db:
                db.execute("SELECT bank_id, content FROM memory_items LIMIT 0")
        except DB_ERRORS:
            ready = False
    return dict(enabled=ready, backend="sqlite", readable_banks=read, writable_banks=write,
                specialty=specialty.overview(actor.role) if ready else None)


def transaction(action, *args):
    if enabled():
        try:
            with store.connection(write=True) as db:
                return action(db, *args)
        except DB_ERRORS:
            pass
    fail(503, "MEMORY_UNAVAILABLE", "Memory unavailable")


def preferences(actor, data=None):
    from .contracts import Preferences

    key = (actor.role, str(actor.id))
    if data is None:
        if enabled():
            try:
                with store.connection(write=False) as db:
                    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='communication_preferences'").fetchone():
                        return Preferences()
                    row = db.execute("SELECT settings FROM communication_preferences WHERE role=? AND owner=?", key).fetchone()
                    return Preferences.model_validate_json(row[0]) if row else Preferences()
            except FileNotFoundError:
                return Preferences()
            except DB_ERRORS:
                pass
        fail(503, "MEMORY_UNAVAILABLE", "Memory unavailable")

    def access(db):
        db.execute("""CREATE TABLE IF NOT EXISTS communication_preferences(
            role TEXT, owner TEXT, settings TEXT NOT NULL, PRIMARY KEY(role,owner))""")
        if data == Preferences():
            db.execute("DELETE FROM communication_preferences WHERE role=? AND owner=?", key)
        else:
            db.execute("INSERT OR REPLACE INTO communication_preferences VALUES(?,?,?)",
                       (*key, data.model_dump_json()))
        return data

    return transaction(access)


def now():
    return datetime.now(timezone.utc).isoformat()


def item(row):
    result = dict(row)
    del result["created_by"], result["source_fingerprint"]
    result["tags"] = guard.tags(json.loads(row["tags"]))
    result["provenance_ids"] = json.loads(row["provenance_ids"])
    result["content"] = guard.clean(row["content"])
    return result


def insert(db, actor, bank, kind, content, tags, version=1, previous=None,
           sources=(), fingerprint=None):
    stamp, key = now(), str(uuid4())
    db.execute("""INSERT INTO memory_items
        (id,bank_id,kind,content,tags,version,supersedes_id,provenance_ids,
         source_fingerprint,created_by,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (key, bank, kind, guard.clean(content), json.dumps(guard.tags(tags)), version,
         previous, json.dumps(sources), fingerprint, str(actor.id), stamp, stamp))
    return item(db.execute("SELECT * FROM memory_items WHERE id=?", (key,)).fetchone())


async def retain(actor, data):
    authorize([data.bank_id], banks(actor)[1])
    guard.confirm(data)
    guard.check_source(data.source)
    result = await asyncio.to_thread(transaction, insert, actor, data.bank_id, data.kind,
                                     guard.clean(data.content), guard.tags(data.tags))
    await hindsight.mirror(result)
    return result


def feedback(actor, data):
    banks(actor)
    guard.confirm(data)
    if actor.role == "patient" and "note" in data.model_fields_set:
        guard.reject()
    note = guard.clean(data.note, 200) if data.note is not None else None
    if data.workspace_tab is not None:
        guard.clean(data.workspace_tab, 32)
    request_id = data.request_id
    if request_id is not None:
        try:
            UUID(request_id)
        except ValueError:
            request_id = guard.clean(request_id, 100)
        else:
            request_id = "sha256:" + hashlib.sha256(request_id.encode()).hexdigest()[:16]

    def save(db):
        db.execute("INSERT INTO memory_feedback VALUES (?,?,?,?,?,?,?,?,?)",
                   (str(uuid4()), actor.role, data.signal, data.workspace_tab, data.query_mode,
                    json.dumps(data.tools), request_id, note, now()))
        return {"accepted": True}

    return transaction(save)


def delete(actor, key):
    allowed = banks(actor)[1]
    authorize([], allowed)

    def remove(db):
        row = db.execute("SELECT bank_id, kind FROM memory_items WHERE id=?", (key,)).fetchone()
        if not row or row[0] not in allowed:
            fail(404, "MEMORY_NOT_FOUND", "Memory item unavailable")
        if row["kind"] == "experience":
            store.invalidate_models(db, row["bank_id"], key, now())
        db.execute("DELETE FROM memory_items WHERE id=?", (key,))
        return {"deleted": True}

    return transaction(remove)


def tokens(text):
    words = set()
    for word in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]{2,}", guard.normalize(text).lower()):
        if word.isascii():
            words.add(word)
        else:
            words.update(word[i:i+2] for i in range(len(word)-1))
    return words


def similarity(a, b):
    return len(a & b) / len(a | b) if a and b else 0


def consolidate(db, actor, bank):
    rows = store.recent_experiences(db, bank)
    clusters = []
    for row in rows:
        terms = tokens(guard.clean(row["content"]))
        for seed, group in clusters:
            if similarity(seed, terms) >= 0.55:
                group.append(row)
                break
        else:
            clusters.append((terms, [row]))

    models = db.execute("""SELECT * FROM memory_items WHERE bank_id=? AND status='active'
                           AND kind='mental_model' ORDER BY id""", (bank,)).fetchall()
    # Compare lineage, not boilerplate shared by every generated model.
    provenance = {m["id"]: set(json.loads(m["provenance_ids"])) for m in models}
    counts = dict(scanned=len(rows), created=0, updated=0)
    for _, group in clusters:
        if len(group) < 2:
            continue
        ids = [r["id"] for r in group]
        digest = hashlib.sha256((bank + ":v1:" + ",".join(ids)).encode()).hexdigest()
        sources = set(ids)
        subsumed = [m for m in models if provenance[m["id"]] < sources]
        prior = db.execute("SELECT status FROM memory_items WHERE bank_id=? AND source_fingerprint=?",
                           (bank, digest)).fetchone()
        for model in subsumed:
            db.execute("UPDATE memory_items SET status='superseded',updated_at=? WHERE id=?",
                       (now(), model["id"]))
            models.remove(model)
        if prior:
            if prior["status"] == "active":
                continue
            db.execute("UPDATE memory_items SET source_fingerprint=NULL WHERE bank_id=? AND source_fingerprint=?",
                       (bank, digest))
        previous = max(subsumed or models, key=lambda m: similarity(sources, provenance[m["id"]]), default=None)
        parent, version = None, 1
        if previous and sources & provenance[previous["id"]]:
            parent, version = previous["id"], previous["version"] + 1
            if not subsumed:
                models.remove(previous)
                db.execute("UPDATE memory_items SET status='superseded',updated_at=? WHERE id=?",
                           (now(), parent))
        tags = sorted({tag for r in group for tag in guard.tags(json.loads(r["tags"]))})[:7]
        topic = "、".join(tags) or "记录核对"
        content = (f"去标识化经验模式 v{version}：基于 {len(ids)} 条相似经验，"
                   f"常见主题：{topic}。仅作提示，需结合当前证据。")
        try:
            guard.clean(topic)
            guard.clean(content)
        except Problem:
            tags = []
            content = (f"去标识化经验模式 v{version}：基于 {len(ids)} 条相似经验，"
                       f"常见主题：记录核对。仅作提示，需结合当前证据。")
        insert(db, actor, bank, "mental_model", content, tags, version, parent, ids, digest)
        counts["updated" if parent else "created"] += 1
    return counts


def reflect(actor, data):
    authorize([data.bank_id], banks(actor)[1])
    guard.confirm(data)
    return transaction(consolidate, actor, data.bank_id)


def patient_safe(result):
    # Version and sample count are template metadata, never clinical values.
    text = re.sub(r"^去标识化经验模式 v\d+:基于 \d+ 条相似经验,", "", result["content"])
    return not re.search(f"{JARGON}|{UNSAFE}|分诊|复发风险|分型|良性|恶性",
                         compact(text + " ".join(result["tags"])), re.I)


def listing(actor, requested=None, kind=None, limit=50, offset=0, query=None):
    readable = banks(actor)[0]
    selected = readable if requested is None else list(dict.fromkeys(requested))
    authorize(selected, readable)
    empty = {"items": [], "total": 0}
    if not enabled() or not selected:
        return empty
    if actor.role == "patient" or query is not None:
        kind = "mental_model"
    terms = tokens(guard.clean(query, 1000)) if query is not None else set()
    sql = " FROM memory_items WHERE status='active' AND bank_id IN (" + ",".join(
        "?" for _ in selected) + ")"
    if kind:
        sql += " AND kind=?"
        selected.append(kind)
    results = []
    try:
        with store.connection() as db:
            page = "SELECT *" + sql + " ORDER BY created_at DESC,id"
            if query is None:
                # Patient visibility depends on the cleaned content, before pagination.
                if actor.role == "patient":
                    def visible(content, tags):
                        try:
                            return patient_safe(dict(content=guard.clean(content), tags=guard.tags(json.loads(tags))))
                        except (Problem, ValueError):
                            return False

                    db.create_function("patient_visible", 2, visible)
                    sql += " AND patient_visible(content,tags)"
                total = db.execute("SELECT COUNT(*)" + sql, selected).fetchone()[0]
                page = "SELECT *" + sql + " ORDER BY created_at DESC,id LIMIT ? OFFSET ?"
                selected.extend((limit, offset))
            for row in db.execute(page, selected):
                try:
                    result = item(row)
                except Problem:
                    continue
                if actor.role == "patient" and not patient_safe(result):
                    continue
                results.append(result)
    except DB_ERRORS:
        return empty
    if query is None:
        return {"items": results, "total": total}
    results.sort(key=lambda r: similarity(terms, tokens(r["content"])), reverse=True)
    return {"items": results[offset:offset + limit], "total": len(results)}


async def recall_hints(actor, query: str, workspace_tab: str | None = None, limit: int = 3) -> list[str]:
    try:
        result = await asyncio.to_thread(listing, actor, query=query, limit=max(0, min(limit, 3)))
        return [r["content"][:300] for r in result["items"]]
    except Exception:
        return []
