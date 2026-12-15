"""Schema at revision 0002. Keep revision 0001 metadata unchanged."""
from sqlalchemy import CheckConstraint, Column, MetaData, String, Table

from .schema_v1 import ref, schema as previous_schema, ts, uid

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

triage_override = Table(
    "triage_override", schema,
    uid(primary_key=True),
    ref("assessment_id", "triage_assessment.id", nullable=False, unique=True),
    Column("level", String(16), nullable=False),
    Column("reason_code", String(32), nullable=False),
    uid("reviewer_id", nullable=False),
    ts("reviewed_at", nullable=False),
    CheckConstraint("level IN ('routine', 'priority', 'urgent')"),
)
