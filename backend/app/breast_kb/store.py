import hashlib
import json
import os
import sqlite3
import threading
from contextlib import contextmanager, closing
from pathlib import Path
from uuid import uuid4

from ..domain import fail
from . import contracts as C

_lock = threading.Lock()
_SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_documents (
  id TEXT PRIMARY KEY,
  scope TEXT NOT NULL CHECK (scope IN ('public','clinical_staff')),
  title TEXT NOT NULL,
  source_type TEXT NOT NULL CHECK (source_type IN ('note','file','url')),
  filename TEXT, media_type TEXT, source_url TEXT,
  content_sha256 TEXT NOT NULL,
  byte_size INTEGER NOT NULL DEFAULT 0,
  char_count INTEGER NOT NULL,
  chunk_count INTEGER NOT NULL,
  tags TEXT NOT NULL DEFAULT '[]',
  created_by TEXT NOT NULL,          -- actor.id (UUID)
  created_by_role TEXT NOT NULL,
  created_at TEXT NOT NULL,          -- UTC ISO8601
  UNIQUE (scope, content_sha256)
);
CREATE TABLE IF NOT EXISTS kb_chunks (
  id TEXT PRIMARY KEY,
  doc_id TEXT NOT NULL REFERENCES kb_documents(id) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL,
  locator TEXT NOT NULL,
  text TEXT NOT NULL,
  char_start INTEGER, char_end INTEGER,
  embedding BLOB, embedding_model TEXT,   -- nullable; reserved for pluggable provider
  UNIQUE (doc_id, ordinal)
);
CREATE INDEX IF NOT EXISTS ix_kb_documents_scope_created ON kb_documents(scope, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_kb_chunks_doc_ordinal ON kb_chunks(doc_id, ordinal);
"""


def db_path() -> Path:
    path = Path(os.getenv("AGENT_KB_PATH") or Path(os.getenv("RUNTIME_DIR", "runtime")) / "knowledge_base.db").resolve()
    if path.name.lower() == "demo.db":
        raise OSError("Invalid knowledge base path")
    return path


@contextmanager
def connection(write=False):
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=5000")
        db.execute("PRAGMA foreign_keys=ON")
        with _lock:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables - {"kb_documents", "kb_chunks"} or version not in (0, 1):
                raise sqlite3.DatabaseError("Not a knowledge base")
            if not version:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript("BEGIN IMMEDIATE;"+_SCHEMA+"PRAGMA user_version=1; COMMIT;")
        db.execute("PRAGMA synchronous=NORMAL")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def rows(db, sql, args):
    result = [dict(row) for row in db.execute(sql, args)]
    for row in result:
        if "tags" in row:
            row["tags"] = json.loads(row["tags"])
    return result


def scope_filter(scopes):
    return "scope IN (" + ",".join("?" for _ in scopes) + ")"


def count_documents(scopes):
    with connection() as db:
        return db.execute("SELECT count(*) FROM kb_documents WHERE "+scope_filter(scopes), scopes).fetchone()[0]


def count_chunks():
    with connection() as db:
        return db.execute("SELECT count(*) FROM kb_chunks").fetchone()[0]


def find_duplicate(scope, sha256):
    with connection() as db:
        return db.execute("SELECT id FROM kb_documents WHERE scope=? AND content_sha256=?", (scope, sha256)).fetchone()


def insert_document(doc, chunks):
    with connection(True) as db:
        if (db.execute("SELECT count(*) FROM kb_documents").fetchone()[0] >= C.KB_MAX_DOCS or
                db.execute("SELECT count(*) FROM kb_chunks").fetchone()[0] + len(chunks) > C.KB_MAX_TOTAL_CHUNKS):
            fail(409, "KB_LIMIT_EXCEEDED", "知识库容量已满")
        try:
            db.execute("""INSERT INTO kb_documents VALUES
                (:id,:scope,:title,:source_type,:filename,:media_type,:source_url,:content_sha256,
                 :byte_size,:char_count,:chunk_count,:tags,:created_by,:created_by_role,:created_at)""",
                dict(doc, tags=json.dumps(doc["tags"], ensure_ascii=False)))
        except sqlite3.IntegrityError:
            fail(409, "KB_DUPLICATE", "该范围内已有相同资料")
        _insert_chunks(db, doc, chunks)


def _insert_chunks(db, doc, chunks):
    db.executemany("""INSERT INTO kb_chunks(id,doc_id,ordinal,locator,text,char_start,char_end)
                      VALUES(?,?,?,?,?,?,?)""",
                   [(str(uuid4()), doc["id"], c.ordinal, c.locator, c.text, c.char_start, c.char_end) for c in chunks])


def update_document(doc_id, prepare):
    """Authorize and prepare changes against the locked row before replacing chunks."""
    with connection(True) as db:
        found = rows(db, "SELECT * FROM kb_documents WHERE id=?", (str(doc_id),))
        if not found:
            fail(404, "NOT_FOUND", "资料不存在")
        doc = found[0]
        chunks = prepare(doc)
        if db.execute("""SELECT 1 FROM kb_documents
                         WHERE scope=:scope AND content_sha256=:content_sha256 AND id<>:id""", doc).fetchone():
            fail(409, "KB_DUPLICATE", "该范围内已有相同资料")
        if chunks is not None:
            db.execute("DELETE FROM kb_chunks WHERE doc_id=?", (doc["id"],))
            if db.execute("SELECT count(*) FROM kb_chunks").fetchone()[0] + len(chunks) > C.KB_MAX_TOTAL_CHUNKS:
                fail(409, "KB_LIMIT_EXCEEDED", "知识库容量已满")
            _insert_chunks(db, doc, chunks)
        db.execute("""UPDATE kb_documents SET title=:title, scope=:scope, tags=:tags,
                      content_sha256=:content_sha256, chunk_count=:chunk_count,
                      char_count=:char_count, byte_size=:byte_size WHERE id=:id""",
                   dict(doc, tags=json.dumps(doc["tags"], ensure_ascii=False)))
        return doc


def missing_kb_counts():
    try:
        path = Path(os.getenv("AGENT_MEMORY_PATH") or Path(os.getenv("RUNTIME_DIR", "runtime")) / "agent_memory.db")
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True, timeout=0.2)) as db:
            db.row_factory = sqlite3.Row
            return rows(db, """SELECT workspace_tab, count(*) AS count FROM memory_feedback
                               WHERE signal='missing_kb' GROUP BY workspace_tab
                               ORDER BY count DESC, workspace_tab""", ())
    except (sqlite3.Error, OSError, ValueError):
        return []


def list_documents(scopes, q=None, limit=50, offset=0, tag=None, source_type=None):
    where, args = scope_filter(scopes), list(scopes)
    if tag is not None:
        where += " AND EXISTS (SELECT 1 FROM json_each(kb_documents.tags) WHERE value=?)"
        args.append(tag)
    if source_type is not None:
        where += " AND source_type=?"
        args.append(source_type)
    if q:
        pattern = "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        where += " AND (title LIKE ? ESCAPE '!' OR tags LIKE ? ESCAPE '!')"
        args.extend([pattern, pattern])
    with connection() as db:
        total = db.execute("SELECT count(*) FROM kb_documents WHERE "+where, args).fetchone()[0]
        return rows(db, "SELECT * FROM kb_documents WHERE "+where+" ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",
                    [*args, limit, offset]), total


def get_document(doc_id, scopes):
    with connection() as db:
        found = rows(db, "SELECT * FROM kb_documents WHERE id=? AND "+scope_filter(scopes), [str(doc_id), *scopes])
        return found[0] if found else None


def get_chunks(doc_id, limit=5):
    with connection() as db:
        return rows(db, "SELECT * FROM kb_chunks WHERE doc_id=? ORDER BY ordinal LIMIT ?", (str(doc_id), limit))


def delete_document(doc_id):
    with connection(True) as db:
        found = rows(db, "SELECT * FROM kb_documents WHERE id=?", (str(doc_id),))
        if found:
            db.execute("DELETE FROM kb_documents WHERE id=?", (str(doc_id),))
            return found[0]


def all_chunks(scopes):
    with connection() as db:
        return rows(db, """SELECT c.id chunk_id,doc_id,locator,text,title,filename,scope,source_url,tags,created_at
            FROM kb_chunks c JOIN kb_documents d ON d.id=c.doc_id WHERE """+scope_filter(scopes), scopes)


def _canonical_scopes(scopes):
    allowed = set(scopes or ())
    if not allowed or allowed - {"public", "clinical_staff"}:
        raise ValueError("Invalid knowledge base scopes")
    return tuple(sorted(allowed))


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _version(db, scopes):
    # A heading-only edit replaces chunk IDs and locators even when the body hash is unchanged.
    docs = db.execute("""SELECT id, content_sha256, char_count, created_at, scope, title, tags, chunk_count,
                         (SELECT id FROM kb_chunks WHERE doc_id=kb_documents.id ORDER BY ordinal LIMIT 1)
                         FROM kb_documents WHERE """
                      + scope_filter(scopes), scopes).fetchall()
    path = db.execute("PRAGMA database_list").fetchone()[2]
    return _digest(dict(path=str(Path(path).resolve()), scopes=scopes, count=len(docs),
                        latest=max((r[3] for r in docs), default=None), chars=sum(r[2] for r in docs),
                        documents=_digest(sorted(tuple(r) for r in docs))))


def corpus_version(scopes):
    scopes = _canonical_scopes(scopes)
    with connection() as db:
        return _version(db, scopes)


def corpus_snapshot(scopes):
    scopes = _canonical_scopes(scopes)
    with connection() as db:
        version = _version(db, scopes)
        return version, rows(db, """SELECT c.id chunk_id,doc_id,locator,text,title,filename,scope,source_url,tags,created_at
            FROM kb_chunks c JOIN kb_documents d ON d.id=c.doc_id WHERE """+scope_filter(scopes), scopes)
