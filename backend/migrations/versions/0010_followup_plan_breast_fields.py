"""Support breast follow-up plans alongside encounter-based plans."""
from datetime import datetime, timezone

from alembic import op
from sqlalchemy import CheckConstraint, Column, String, insert, select, text

from app.schema_v9 import workflow_event
from app.schema_v10 import followup_plan

revision = "0010"
down_revision = "0009"


def legacy_checks():
    if op.get_context().dialect.name != "sqlite":
        return ()
    # SQLite's batch table copy does not reflect unnamed CHECK constraints.
    return (
        CheckConstraint("followup_type IN ('post_treatment','surveillance','recall')"),
        CheckConstraint("status IN ('planned','completed')"),
    )


def prepare_workflow_plans():
    conn = op.get_bind()
    rows = conn.execute(
        select(workflow_event)
        .where(workflow_event.c.kind.in_(("followup_plan", "feedback", "task_complete")))
        .order_by(workflow_event.c.created_at, workflow_event.c.id)
    ).mappings().all()
    feedback = {row.id: row for row in rows if row.kind == "feedback"}
    completed = {}
    for row in rows:
        if row.kind == "task_complete":
            linked = feedback.get(row.detail.get("related_id"))
            if linked and linked.patient_id == row.patient_id and linked.detail.get("related_id"):
                completed.setdefault((row.patient_id, linked.detail["related_id"]), row.created_at)

    plans = []
    for row in rows:
        if row.kind != "followup_plan" or not row.detail.get("date"):
            continue
        try:
            scheduled_at = datetime.fromisoformat(row.detail["date"])
            if scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
            scheduled_at = scheduled_at.astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Invalid UTC date for followup_plan event {row.id}") from exc
        completed_at = completed.get((row.patient_id, row.id))
        plans.append({
            "id": row.id, "patient_id": row.patient_id, "followup_type": "recall",
            "scheduled_at": scheduled_at,
            "completed_at": completed_at, "status": "completed" if completed_at else "planned",
            "summary": (row.detail.get("notes") or row.title)[:500],
        })
    return plans


def upgrade():
    # SQLite DDL may survive rollback. Validate all historical dates first.
    plans = prepare_workflow_plans()
    with op.batch_alter_table("followup_plan", table_args=legacy_checks()) as batch:
        batch.alter_column("source_encounter_id", nullable=True)
        batch.alter_column("assessment_id", nullable=True)
        batch.add_column(Column("lesion_nature", String(16), nullable=False, server_default="pending"))
        batch.add_column(Column("recurrence_risk_level", String(16), nullable=False, server_default="unknown"))
        batch.create_check_constraint(
            "ck_followup_lesion_nature", "lesion_nature IN ('pending','benign','malignant','excluded')",
        )
        batch.create_check_constraint(
            "ck_followup_recurrence_risk", "recurrence_risk_level IN ('low','medium','high','unknown')",
        )
    if plans:
        op.get_bind().execute(insert(followup_plan), plans)


def downgrade():
    conn = op.get_bind()
    if conn.scalar(text(
        "SELECT count(*) FROM followup_plan WHERE source_encounter_id IS NULL OR assessment_id IS NULL"
    )):
        raise RuntimeError("Revision 0009 cannot store follow-up plans without legacy encounter and assessment links")
    with op.batch_alter_table("followup_plan", table_args=legacy_checks()) as batch:
        batch.drop_constraint("ck_followup_recurrence_risk", type_="check")
        batch.drop_constraint("ck_followup_lesion_nature", type_="check")
        batch.drop_column("recurrence_risk_level")
        batch.drop_column("lesion_nature")
        batch.alter_column("assessment_id", nullable=False)
        batch.alter_column("source_encounter_id", nullable=False)
