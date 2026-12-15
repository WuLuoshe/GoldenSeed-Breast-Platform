"""Expire legacy limiter pseudonyms and prevent duplicate CT storage."""
from alembic import op
from sqlalchemy import Column, DateTime, String

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("DELETE FROM upload_quota")
    op.create_index("ix_upload_quota_minute", "upload_quota", ["minute"])
    op.create_index("ix_ai_task_requester_status", "ai_task", ["requested_by", "status"])
    op.add_column("ai_task", Column("dispatch_after", DateTime(timezone=True)))
    op.add_column("ct_study", Column("archive_sha256", String(64)))
    op.create_index("uq_ct_study_archive", "ct_study",
                    ["encounter_id", "consent_id", "archive_sha256"], unique=True)


def downgrade():
    op.drop_index("uq_ct_study_archive", table_name="ct_study")
    op.drop_column("ct_study", "archive_sha256")
    op.drop_index("ix_ai_task_requester_status", table_name="ai_task")
    op.drop_column("ai_task", "dispatch_after")
    op.drop_index("ix_upload_quota_minute", table_name="upload_quota")
