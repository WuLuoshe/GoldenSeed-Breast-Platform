"""Frozen schema of revision 0001. Add subsequent schema changes as new revisions."""
from datetime import timezone

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer,
    MetaData, String, Table, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator

schema = MetaData()
doc = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")

def uid(name="id", **kw):
    return Column(name, String(36), **kw)

def ref(name, target, **kw):
    return Column(name, String(36), ForeignKey(target), **kw)

class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def ts(name, **kw):
    return Column(name, UTCDateTime(), **kw)

patient = Table("patient", schema,
    uid(primary_key=True), uid("owner_id", nullable=False, index=True),
    Column("age", Integer, nullable=False), Column("sex", String(20), nullable=False),
    Column("risk_factors", doc, nullable=False), Column("is_simulated", Boolean, nullable=False),
    ts("created_at", nullable=False), CheckConstraint("age BETWEEN 0 AND 120"))
consent = Table("image_ai_consent", schema,
    uid(primary_key=True), ref("patient_id", "patient.id", nullable=False, index=True),
    uid("recorded_by", nullable=False), ts("granted_at", nullable=False),
    ts("revoked_at"), Column("evidence_ref", String(36), nullable=False))
questionnaire_template = Table("questionnaire_template", schema,
    Column("version", String(80), primary_key=True),
    Column("name", String(100), nullable=False), Column("items", doc, nullable=False),
    ts("created_at", nullable=False))
encounter = Table("encounter", schema,
    uid(primary_key=True), ref("patient_id", "patient.id", nullable=False, index=True),
    uid("screener_id", nullable=False), ts("captured_at", nullable=False),
    Column("location_code", String(32)), Column("status", String(24), nullable=False),
    CheckConstraint("status IN ('registered','assessed')"))
questionnaire_response = Table("questionnaire_response", schema,
    uid(primary_key=True), ref("encounter_id", "encounter.id", nullable=False, index=True),
    Column("template_version", String(80), ForeignKey("questionnaire_template.version"), nullable=False),
    Column("answers", doc, nullable=False), uid("author_id", nullable=False),
    ts("created_at", nullable=False), UniqueConstraint("encounter_id", "template_version"))
image = Table("image", schema,
    uid(primary_key=True), ref("encounter_id", "encounter.id", nullable=False, index=True),
    Column("storage_key", String(256), nullable=False, unique=True),
    Column("source", String(20), nullable=False),
    Column("media_type", String(24), nullable=False),
    ref("consent_id", "image_ai_consent.id"), ts("capture_time", nullable=False),
    Column("anatomical_site", String(32)), Column("quality_status", String(16), nullable=False),
    Column("quality_detail", doc),
    CheckConstraint("quality_status IN ('pending','passed','rejected')"))
lesion_annotation = Table("lesion_annotation", schema,
    uid(primary_key=True), ref("image_id", "image.id", nullable=False, index=True),
    Column("coordinates", doc, nullable=False), Column("kind", String(16), nullable=False),
    uid("annotator_id", nullable=False), ts("created_at", nullable=False),
    CheckConstraint("kind IN ('suspicious','benign','uncertain')"))
triage_ruleset = Table("triage_ruleset", schema,
    Column("version", String(80), primary_key=True), Column("rules", doc, nullable=False),
    ts("created_at", nullable=False))
ai_task = Table("ai_task", schema,
    uid(primary_key=True), Column("task_type", String(30), nullable=False),
    ref("encounter_id", "encounter.id", nullable=False, index=True),
    ref("image_id", "image.id"), Column("input_ref", doc, nullable=False),
    uid("requested_by", nullable=False), Column("idempotency_key", String(100), nullable=False),
    Column("request_hash", String(64), nullable=False),
    Column("status", String(12), nullable=False, index=True), Column("result", doc),
    Column("error_code", String(48)), Column("error_message", Text),
    Column("retry_count", Integer, nullable=False), Column("attempt", Integer, nullable=False),
    uid("lease_token"), ts("lease_until"), ts("available_at", nullable=False),
    ts("created_at", nullable=False), ts("started_at"), ts("finished_at"),
    UniqueConstraint("requested_by", "idempotency_key"),
    CheckConstraint("task_type IN ('quality_check','lesion_detection','longitudinal_compare','triage_support')"),
    CheckConstraint("status IN ('pending','running','succeeded','failed','cancelled')"))
triage_assessment = Table("triage_assessment", schema,
    uid(primary_key=True), ref("encounter_id", "encounter.id", nullable=False, index=True),
    ref("task_id", "ai_task.id", nullable=False, unique=True),
    Column("input_summary", doc, nullable=False), Column("level", String(12), nullable=False),
    Column("rule_version", String(80), ForeignKey("triage_ruleset.version"), nullable=False),
    Column("matched_rule", String(80), nullable=False), ts("assessed_at", nullable=False))
followup_plan = Table("followup_plan", schema,
    uid(primary_key=True), ref("patient_id", "patient.id", nullable=False, index=True),
    ref("source_encounter_id", "encounter.id", nullable=False),
    ref("assessment_id", "triage_assessment.id", nullable=False, unique=True),
    Column("followup_type", String(24), nullable=False), ts("scheduled_at", nullable=False),
    ts("completed_at"), Column("status", String(16), nullable=False),
    Column("summary", String(500), nullable=False),
    CheckConstraint("followup_type IN ('post_treatment','surveillance','recall')"),
    CheckConstraint("status IN ('planned','completed')"))
audit_log = Table("audit_log", schema,
    uid(primary_key=True), Column("actor_id", String(40), nullable=False),
    Column("action", String(48), nullable=False), Column("target_type", String(32), nullable=False),
    Column("target_id", String(36), nullable=False, index=True), ts("timestamp", nullable=False, index=True),
    Column("ip", String(45)), Column("detail", doc, nullable=False))
upload_quota = Table("upload_quota", schema,
    uid("actor_id", primary_key=True), Column("minute", Integer, primary_key=True),
    Column("used", Integer, nullable=False))
