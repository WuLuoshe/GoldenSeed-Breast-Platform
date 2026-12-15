"""Support workspace lists and image pages with composite indexes."""
from alembic import op

from app.schema_v7 import WORKSPACE_INDEXES

revision = "0007"
down_revision = "0006"


def upgrade():
    for name, table, columns in WORKSPACE_INDEXES:
        op.create_index(name, table, list(columns))


def downgrade():
    for name, table, _ in reversed(WORKSPACE_INDEXES):
        op.drop_index(name, table_name=table)
