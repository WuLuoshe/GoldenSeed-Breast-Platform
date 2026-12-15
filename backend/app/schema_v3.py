"""Schema at revision 0003. Earlier migration metadata stays intact."""
from sqlalchemy import Column, MetaData, String, Table

from .schema_v1 import doc, ts, uid
from .schema_v2 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    if table.name != "audit_log":
        table.to_metadata(schema)

audit_log = Table(
    "audit_log", schema,
    uid(primary_key=True),
    Column("actor_id", String(40), nullable=False),
    Column("action", String(48), nullable=False),
    Column("target_type", String(32), nullable=False),
    Column("target_id", String(36), nullable=False, index=True),
    ts("timestamp", nullable=False, index=True),
    Column("detail", doc, nullable=False),
)
