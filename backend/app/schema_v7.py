"""Indexes for workspace cursor pagination."""
from sqlalchemy import Index, MetaData

from .schema_v5 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

WORKSPACE_INDEXES = (
    ("ix_patient_created_id", "patient", ("created_at", "id")),
    ("ix_patient_owner_created_id", "patient", ("owner_id", "created_at", "id")),
    ("ix_encounter_captured_id", "encounter", ("captured_at", "id")),
    ("ix_encounter_patient_captured_id", "encounter", ("patient_id", "captured_at", "id")),
    ("ix_image_encounter_capture_id", "image", ("encounter_id", "capture_time", "id")),
    ("ix_followup_patient_scheduled_id", "followup_plan", ("patient_id", "scheduled_at", "id")),
)
for name, table, columns in WORKSPACE_INDEXES:
    Index(name, *(schema.tables[table].c[column] for column in columns))
