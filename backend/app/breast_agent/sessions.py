"""Opt-in display history. No agent, retrieval or memory integration."""
import os
import re
import sqlite3
import unicodedata
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field, StrictBool

from ..breast_kb.phi_guard import normalize_phi_text, scan_kb_phi
from ..contracts import Strict
from ..domain import Problem, fail

Role = Literal["user", "assistant"]


class SessionCreateIn(Strict):
    title: str = Field(default="新对话", min_length=1, max_length=80)
    confirm_no_phi: StrictBool = False


class SessionMessageIn(Strict):
    role: Role
    content: str = Field(min_length=1, max_length=2000)
    confirm_no_phi: StrictBool = False


class SessionOut(Strict):
    id: UUID
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class SessionMessageOut(Strict):
    id: UUID
    session_id: UUID
    role: Role
    content: str
    ordinal: int
    created_at: datetime


class SessionDetailOut(SessionOut):
    messages: list[SessionMessageOut]


class SessionListOut(Strict):
    items: list[SessionOut]
    total: int


class SessionDeleted(Strict):
    deleted: Literal[True]


def reject_phi():
    fail(422, "SESSION_PHI_REJECTED", "Confirm de-identification and remove personal identifiers")


def session_clean(text, confirmed, limit):
    if not confirmed:
        reject_phi()
    clean = normalize_phi_text(text)
    check = re.sub(r"(?<=\d)[·:*：、]+(?=\d)", "", clean)
    if not re.search(r"[^\s\u2800\u3164\u115f\u1160\uffa0\u200b-\u200f\u2060\ufeff]", check):
        reject_phi()
    if len(clean) > limit or re.search(
        r"@|://|www\.|\b[\w-]+\.[a-z]{2,}\b|\d{8,}|名\s*字|护\s*照", check, re.I
    ):
        reject_phi()
    try:
        scan_kb_phi(check)
    except Problem:
        reject_phi()
    return clean


_LOCK = Lock()
_SCHEMA = (
    """CREATE TABLE agent_sessions(
        id TEXT PRIMARY KEY, actor_role TEXT NOT NULL, actor_id TEXT NOT NULL,
        title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE agent_session_messages(
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES agent_sessions(id) ON DELETE CASCADE,
        ordinal INTEGER NOT NULL, role TEXT NOT NULL CHECK(role IN ('user','assistant')),
        content TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(session_id, ordinal))""",
    """CREATE INDEX ix_agent_sessions_owner_updated
        ON agent_sessions(actor_role, actor_id, updated_at DESC)""",
)


def db_path():
    root = Path(os.getenv("RUNTIME_DIR", "runtime"))
    path = Path(os.getenv("AGENT_SESSIONS_PATH") or root / "agent_sessions.db").resolve()
    reserved = [root / "demo.db", root / "knowledge_base.db", root / "agent_memory.db"]
    reserved.extend(Path(os.environ[k]) for k in ("AGENT_KB_PATH", "AGENT_MEMORY_PATH") if os.getenv(k))
    if path.name.lower() == "demo.db" or any(
        path == p.resolve() or (path.exists() and p.exists() and path.samefile(p)) for p in reserved
    ):
        raise OSError("Reserved database")
    return path


def _check_schema(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not tables and version == 0:
        return False
    if version != 1 or tables != {"agent_sessions", "agent_session_messages"}:
        raise sqlite3.DatabaseError("Unexpected schema")
    return True


@contextmanager
def _connection(write=False):
    try:
        with _LOCK:
            path = db_path()
            if not write and not path.exists():
                yield None
                return
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
            uri = path.as_uri() + ("?mode=rwc" if write else "?mode=rw")
            with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA busy_timeout=5000")
                db.execute("PRAGMA foreign_keys=ON")
                if write:
                    _check_schema(db)
                    db.execute("PRAGMA journal_mode=WAL")
                    db.execute("BEGIN IMMEDIATE")
                else:
                    db.execute("BEGIN")
                if not _check_schema(db):
                    if not write:
                        yield None
                        return
                    for statement in _SCHEMA:
                        db.execute(statement)
                    db.execute("PRAGMA user_version=1")
                yield db
    except (sqlite3.Error, OSError, ValueError):
        fail(503, "SESSION_STORE_UNAVAILABLE", "Session storage unavailable")


_SUMMARY = """SELECT s.id, title, s.created_at, updated_at,
    (SELECT COUNT(*) FROM agent_session_messages WHERE session_id=s.id) AS message_count
    FROM agent_sessions s WHERE actor_role=? AND actor_id=?"""


def _owned(db, actor, sid):
    row = db and db.execute(_SUMMARY + " AND s.id=?", (actor.role, actor.id, sid)).fetchone()
    if not row:
        fail(404, "NOT_FOUND", "Resource not found")
    return dict(row)


def _check_limit(count):
    if count >= 50:
        fail(409, "SESSION_LIMIT_EXCEEDED", "Session or message limit exceeded")


def _total(db, actor):
    return db.execute("SELECT COUNT(*) FROM agent_sessions WHERE actor_role=? AND actor_id=?",
                      (actor.role, actor.id)).fetchone()[0]


def create(actor, data):
    title = session_clean(data.title, data.confirm_no_phi, 80)
    with _connection(write=True) as db:
        _check_limit(_total(db, actor))
        sid = str(uuid4())
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        db.execute("INSERT INTO agent_sessions VALUES (?,?,?,?,?,?)",
                   (sid, actor.role, actor.id, title, now, now))
        return SessionOut(**_owned(db, actor, sid))


def list_sessions(actor, limit, offset):
    with _connection() as db:
        if db is None:
            return SessionListOut(items=[], total=0)
        rows = db.execute(_SUMMARY + " ORDER BY updated_at DESC, s.id DESC LIMIT ? OFFSET ?",
                          (actor.role, actor.id, limit, offset))
        return SessionListOut(items=[dict(r) for r in rows], total=_total(db, actor))


def detail(actor, sid):
    with _connection() as db:
        summary = _owned(db, actor, sid)
        rows = db.execute("""SELECT m.* FROM agent_session_messages m
            JOIN agent_sessions s ON s.id=m.session_id
            WHERE s.actor_role=? AND s.actor_id=? AND s.id=? ORDER BY ordinal ASC""",
                          (actor.role, actor.id, sid))
        return SessionDetailOut(**summary, messages=[dict(r) for r in rows])


def append(actor, sid, data):
    with _connection(write=True) as db:
        count = _owned(db, actor, sid)["message_count"]
        content = session_clean(data.content, data.confirm_no_phi, 2000)
        _check_limit(count)
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        message = dict(id=str(uuid4()), session_id=sid, ordinal=count + 1,
                       role=data.role, content=content, created_at=now)
        db.execute("""INSERT INTO agent_session_messages
            VALUES (:id,:session_id,:ordinal,:role,:content,:created_at)""", message)
        db.execute("UPDATE agent_sessions SET updated_at=? WHERE actor_role=? AND actor_id=? AND id=?",
                   (now, actor.role, actor.id, sid))
        return SessionMessageOut(**message)


def delete(actor, sid):
    with _connection(write=True) as db:
        result = db.execute("DELETE FROM agent_sessions WHERE actor_role=? AND actor_id=? AND id=?",
                            (actor.role, actor.id, sid))
        if not result.rowcount:
            fail(404, "NOT_FOUND", "Resource not found")
        return SessionDeleted(deleted=True)
