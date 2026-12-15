"""Core tables and append-only audit guard."""
from alembic import op
from sqlalchemy.schema import CreateIndex, CreateTable, DropTable
from app.schema_v1 import schema

revision = "0001"
down_revision = None

def upgrade():
    for table in schema.sorted_tables:
        op.execute(CreateTable(table))
        for index in sorted(table.indexes, key=lambda item: item.name):
            op.execute(CreateIndex(index))
    if op.get_context().dialect.name == "postgresql":
        op.execute("""CREATE FUNCTION prevent_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'audit_log is append-only'; END; $$""")
        op.execute("""CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE OR TRUNCATE
            ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION prevent_audit_change()""")
        # The runtime login is provisioned by Compose init; the migration owner is separate.
        op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'breastcare_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO breastcare_app;
            REVOKE ALL ON audit_log, alembic_version FROM breastcare_app;
            REVOKE UPDATE, DELETE ON questionnaire_template, questionnaire_response, triage_ruleset,
                triage_assessment FROM breastcare_app;
            GRANT SELECT, INSERT ON audit_log TO breastcare_app;
            GRANT SELECT ON alembic_version TO breastcare_app;
            END IF; END $$""")
    else:
        for operation in ("UPDATE", "DELETE"):
            op.execute(f"CREATE TRIGGER audit_no_{operation.lower()} BEFORE {operation} "
                       "ON audit_log BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END")

def downgrade():
    for table in reversed(schema.sorted_tables):
        op.execute(DropTable(table))
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP FUNCTION prevent_audit_change()")
