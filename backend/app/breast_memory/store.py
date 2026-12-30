import os
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path

_lock = threading.Lock()
_TABLES = {"memory_items", "memory_feedback"}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_items(
  id TEXT PRIMARY KEY, bank_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('experience','observation','mental_model')),
  content TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '[]',
  version INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','superseded')),
  supersedes_id TEXT, provenance_ids TEXT NOT NULL DEFAULT '[]',
  source_fingerprint TEXT, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL, UNIQUE(bank_id, source_fingerprint)
);
CREATE TABLE IF NOT EXISTS memory_feedback(
  id TEXT PRIMARY KEY, role TEXT NOT NULL, signal TEXT NOT NULL,
  workspace_tab TEXT, query_mode TEXT, tools TEXT NOT NULL DEFAULT '[]',
  request_id TEXT, note TEXT, created_at TEXT NOT NULL
);
"""


def recent_experiences(db, bank):
    return db.execute("""SELECT * FROM (
        SELECT * FROM memory_items WHERE bank_id=? AND status='active' AND kind='experience'
        ORDER BY created_at DESC, id LIMIT 200
    ) ORDER BY id""", (bank,)).fetchall()


def invalidate_models(db, bank, key, stamp):
    db.execute("""UPDATE memory_items SET status='superseded', updated_at=?, source_fingerprint=NULL
                  WHERE bank_id=? AND kind='mental_model' AND status='active'
                  AND EXISTS (SELECT 1 FROM json_each(provenance_ids) WHERE value=?)""",
               (stamp, bank, key))


def db_path():
    path = Path(os.getenv("AGENT_MEMORY_PATH") or
                Path(os.getenv("RUNTIME_DIR", "runtime")) / "agent_memory.db").resolve()
    if path.name.lower() == "demo.db":
        raise OSError("Invalid memory path")
    return path


@contextmanager
def connection(write=False, initialize=False):
    path = db_path()
    if write or initialize:
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.is_file():
        raise FileNotFoundError("Memory unavailable")
    readonly = not (write or initialize)
    target = path.as_uri() + "?mode=ro" if readonly else path
    with _lock, closing(sqlite3.connect(target, uri=readonly, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=5000")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        tables.discard("communication_preferences")
        if tables - _TABLES or version not in (0, 1) or (version == 1 and tables != _TABLES):
            raise OSError("Unexpected memory database")
        if write or initialize:
            db.execute("PRAGMA journal_mode=WAL")
            if not version:
                db.executescript("BEGIN IMMEDIATE;" + _SCHEMA + "PRAGMA user_version=1; COMMIT;")
        else:
            db.execute("PRAGMA query_only=ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        elif not initialize:
            # COUNT and the page query must share a snapshot across worker processes.
            db.execute("BEGIN")
        with db:
            yield db
