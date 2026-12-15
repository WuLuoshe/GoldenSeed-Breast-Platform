"""Persist shared breast workflow events."""
from alembic import op
from sqlalchemy.schema import CreateIndex, CreateTable, DropTable
from app.schema_v9 import NEW_TABLES
revision = '0009'
down_revision = '0008'

def upgrade():
    for table in NEW_TABLES:
        op.execute(CreateTable(table))
        for index in table.indexes:
            op.execute(CreateIndex(index))
    if op.get_context().dialect.name == 'postgresql':
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            GRANT SELECT, INSERT ON breast_workflow_event TO breastcare_app;
            END IF; END $$""")

def downgrade():
    for table in reversed(NEW_TABLES):
        op.execute(DropTable(table))
