"""Shared workflow events supplement the canonical patient and breast profile."""
from sqlalchemy import Column, MetaData, String, Table
from .schema_v1 import ref, ts, uid, doc
from .schema_v8 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

workflow_event = Table('breast_workflow_event', schema,
    uid(primary_key=True), ref('patient_id', 'patient.id', nullable=False, index=True),
    uid('author_id', nullable=False), Column('role', String(20), nullable=False),
    Column('kind', String(30), nullable=False), Column('title', String(120), nullable=False),
    Column('detail', doc, nullable=False), ts('created_at', nullable=False))
NEW_TABLES = (workflow_event,)
