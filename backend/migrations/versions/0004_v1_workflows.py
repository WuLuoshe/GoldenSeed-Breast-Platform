"""Add the V1.0 portal, lesion, review and CT workflows."""
from alembic import op
from sqlalchemy.schema import CreateIndex, CreateTable, DropTable

from app.schema_v4 import NEW_TABLES

revision = "0004"
down_revision = "0003"


def upgrade():
    for table in NEW_TABLES:
        op.execute(CreateTable(table))
        for index in sorted(table.indexes, key=lambda item: item.name):
            op.execute(CreateIndex(index))
    if op.get_context().dialect.name == "postgresql":
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            GRANT SELECT, INSERT ON portal_account, lesion, lesion_observation, model_review,
                ct_study, ct_marker TO breastcare_app;
            GRANT DELETE ON portal_account TO breastcare_app;
            END IF; END $$""")


def downgrade():
    for table in reversed(NEW_TABLES):
        op.execute(DropTable(table))
