"""Breast tumor clinical profile schema (revision 0008)."""
from sqlalchemy import CheckConstraint, Column, Float, MetaData, String, Table

from .schema_v1 import ref, ts, uid
from .schema_v7 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

breast_clinical_profile = Table(
    "breast_clinical_profile",
    schema,
    ref("patient_id", "patient.id", primary_key=True),
    Column("lesion_nature", String(16), nullable=False, server_default="pending"),
    Column("management_stage", String(24), nullable=False, server_default="stage1_assessment"),
    Column("er_status", String(16)),
    Column("er_percent", Float),
    Column("pr_status", String(16)),
    Column("pr_percent", Float),
    Column("her2_status", String(16)),
    Column("ki67_percent", Float),
    Column("molecular_subtype", String(32)),
    Column("pcr_response", String(20), nullable=False, server_default="not_applicable"),
    Column("recurrence_risk_score", Float),
    Column("recurrence_risk_level", String(16)),
    Column("clinical_summary", String(1000), nullable=False, server_default=""),
    uid("updated_by", nullable=False),
    ts("updated_at", nullable=False),
    CheckConstraint("lesion_nature IN ('pending','benign','malignant','excluded')"),
    CheckConstraint(
        "management_stage IN ('stage1_assessment','stage2_benign','stage2_malignant','stage3_followup','closed')"
    ),
    CheckConstraint("er_status IS NULL OR er_status IN ('positive','negative','unknown')"),
    CheckConstraint("er_percent IS NULL OR (er_percent >= 0 AND er_percent <= 100)"),
    CheckConstraint("pr_status IS NULL OR pr_status IN ('positive','negative','unknown')"),
    CheckConstraint("pr_percent IS NULL OR (pr_percent >= 0 AND pr_percent <= 100)"),
    CheckConstraint(
        "her2_status IS NULL OR her2_status IN ('0','1+','2+','3+','positive','negative','equivocal','unknown')"
    ),
    CheckConstraint("ki67_percent IS NULL OR (ki67_percent >= 0 AND ki67_percent <= 100)"),
    CheckConstraint("pcr_response IN ('not_applicable','pending','pCR','non_pCR')"),
    CheckConstraint(
        "recurrence_risk_score IS NULL OR (recurrence_risk_score >= 0 AND recurrence_risk_score <= 1)"
    ),
    CheckConstraint(
        "recurrence_risk_level IS NULL OR recurrence_risk_level IN ('low','medium','high','unknown')"
    ),
)

NEW_TABLES = (breast_clinical_profile,)
