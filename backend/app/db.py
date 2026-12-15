import json
import re
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import delete, event, insert, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from . import settings as cfg
from .schema_v1 import upload_quota
from .schema_v3 import audit_log

_INVALID_POSTGRES_JSON_STRING = re.compile(r"[\x00\ud800-\udfff]")


def _postgres_json_dumps(value):
    # Reject values JSONB cannot store before PostgreSQL can log their context.
    encoded = json.dumps(value, allow_nan=False)
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item)
            pending.extend(item.values())
        elif isinstance(item, (list, tuple)):
            pending.extend(item)
        elif isinstance(item, str) and _INVALID_POSTGRES_JSON_STRING.search(item):
            raise ValueError("Unsupported character in PostgreSQL JSON")
    return encoded


database_url = make_url(cfg.DATABASE_URL)
json_options = {"json_serializer": _postgres_json_dumps} if database_url.get_backend_name() == "postgresql" else {}
engine = create_async_engine(database_url, poolclass=NullPool, hide_parameters=True, **json_options)
if engine.dialect.name == "sqlite":
    @event.listens_for(engine.sync_engine, "connect")
    def sqlite_setup(conn, _):
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

def uid():
    return str(uuid4())

def now():
    return datetime.now(timezone.utc)

def aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

async def one(conn, table, *where):
    return (await conn.execute(select(table).where(*where))).mappings().first()

async def reserve_sqlite_write(conn):
    if conn.dialect.name == "sqlite":
        await conn.exec_driver_sql("BEGIN IMMEDIATE")

async def expire_quotas(conn, minute):
    await conn.execute(delete(upload_quota).where(upload_quota.c.minute < minute - 1))

async def audit(conn, actor, action, kind, target, **detail):
    await conn.execute(insert(audit_log).values(id=uid(), actor_id=actor, action=action,
        target_type=kind, target_id=target, timestamp=now(), detail=detail))
