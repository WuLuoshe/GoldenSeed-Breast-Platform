"""Remove stored client addresses while preserving append-only audit events."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"


def upgrade():
    op.drop_column("audit_log", "ip")
    # Legacy login keys used an unkeyed hash. Quotas are transient.
    op.execute("DELETE FROM upload_quota")


def downgrade():
    op.add_column("audit_log", sa.Column("ip", sa.String(45), nullable=True))
