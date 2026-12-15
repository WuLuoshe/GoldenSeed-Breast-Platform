"""V1.0 portal, lesion identity, review and CT tables."""
from sqlalchemy import CheckConstraint, Column, MetaData, String, Table

from .schema_v1 import doc, ref, ts, uid
from .schema_v3 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

portal_account = Table("portal_account", schema,
    uid(primary_key=True), ref("patient_id", "patient.id", nullable=False, unique=True),
    Column("username", String(32), nullable=False, unique=True),
    Column("password_hash", String(128), nullable=False), ts("created_at", nullable=False))
lesion = Table("lesion", schema,
    uid(primary_key=True), ref("patient_id", "patient.id", nullable=False, index=True),
    ref("first_encounter_id", "encounter.id", nullable=False),
    Column("anatomical_site", String(32), nullable=False), ts("created_at", nullable=False))
lesion_observation = Table("lesion_observation", schema,
    ref("annotation_id", "lesion_annotation.id", primary_key=True),
    ref("lesion_id", "lesion.id", nullable=False, index=True), ts("linked_at", nullable=False))
model_review = Table("model_review", schema,
    uid(primary_key=True), ref("task_id", "ai_task.id", nullable=False, index=True),
    uid("reviewer_id", nullable=False), Column("decision", String(12), nullable=False),
    Column("notes", String(1000), nullable=False), Column("corrected_result", doc),
    ts("reviewed_at", nullable=False),
    CheckConstraint("decision IN ('approved','corrected','rejected')"))
ct_study = Table("ct_study", schema,
    uid(primary_key=True), ref("encounter_id", "encounter.id", nullable=False, index=True),
    ref("consent_id", "image_ai_consent.id", nullable=False),
    Column("storage_key", String(256), nullable=False, unique=True),
    Column("geometry", doc, nullable=False), ts("created_at", nullable=False))
ct_marker = Table("ct_marker", schema,
    uid(primary_key=True), ref("study_id", "ct_study.id", nullable=False, index=True),
    ref("lesion_id", "lesion.id"), uid("author_id", nullable=False),
    Column("label_code", String(32), nullable=False), Column("voxel_xyz", doc, nullable=False),
    Column("lps_mm", doc, nullable=False), ts("created_at", nullable=False))

NEW_TABLES = (portal_account, lesion, lesion_observation, model_review, ct_study, ct_marker)
