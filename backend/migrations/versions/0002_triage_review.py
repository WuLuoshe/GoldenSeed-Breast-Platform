"""Record the specialist decision separately from the rules assessment."""
from alembic import op
from sqlalchemy.schema import CreateTable, DropTable

from app.schema_v2 import triage_override

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute(CreateTable(triage_override))
    if op.get_context().dialect.name == "postgresql":
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            GRANT SELECT, INSERT ON triage_override TO breastcare_app;
            END IF; END $$""")


def downgrade():
    op.execute(DropTable(triage_override))
