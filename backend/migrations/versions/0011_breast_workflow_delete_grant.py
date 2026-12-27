"""Allow the runtime role to update and delete breast workflow events."""
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade():
    if op.get_context().dialect.name == "postgresql":
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            GRANT UPDATE, DELETE ON breast_workflow_event TO breastcare_app;
            END IF; END $$""")


def downgrade():
    if op.get_context().dialect.name == "postgresql":
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            REVOKE UPDATE, DELETE ON breast_workflow_event FROM breastcare_app;
            END IF; END $$""")
