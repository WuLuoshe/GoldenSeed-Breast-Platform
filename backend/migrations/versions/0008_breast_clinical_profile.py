"""Add breast tumor clinical profile table (lesion nature, stage, IHC, pCR, recurrence risk)."""
from alembic import op
from sqlalchemy.schema import CreateIndex, CreateTable, DropTable

from app.schema_v8 import NEW_TABLES

revision = "0008"
down_revision = "0007"


def upgrade():
    for table in NEW_TABLES:
        op.execute(CreateTable(table))
        for index in sorted(table.indexes, key=lambda item: item.name):
            op.execute(CreateIndex(index))
    if op.get_context().dialect.name == "postgresql":
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            GRANT SELECT, INSERT, UPDATE ON breast_clinical_profile TO breastcare_app;
            END IF; END $$""")


def downgrade():
    for table in reversed(NEW_TABLES):
        op.execute(DropTable(table))
