"""Follow-up plan fields for the shared breast workflow."""
from sqlalchemy import CheckConstraint, Column, MetaData, String

from .schema_v9 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

followup_plan = schema.tables["followup_plan"]
# Breast plans are entered directly in the patient record without a triage task.
followup_plan.c.source_encounter_id.nullable = True
followup_plan.c.assessment_id.nullable = True
followup_plan.append_column(Column("lesion_nature", String(16), nullable=False, server_default="pending"))
followup_plan.append_column(Column("recurrence_risk_level", String(16), nullable=False, server_default="unknown"))
followup_plan.append_constraint(CheckConstraint(
    "lesion_nature IN ('pending','benign','malignant','excluded')", name="ck_followup_lesion_nature",
))
followup_plan.append_constraint(CheckConstraint(
    "recurrence_risk_level IN ('low','medium','high','unknown')", name="ck_followup_recurrence_risk",
))
