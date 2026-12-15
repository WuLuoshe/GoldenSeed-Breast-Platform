"""Replace stored request keys with actor-scoped fingerprints."""
from alembic import op
from sqlalchemy import bindparam, select, update

from app.idempotency import fingerprint
from app.schema_v5 import task
from app.storage import object_map_key

revision = "0006"
down_revision = "0005"


def upgrade():
    if op.get_context().as_sql:
        raise RuntimeError("Run revision 0006 online with the existing object-map key")
    conn = op.get_bind()
    pending = select(task.c.id, task.c.requested_by, task.c.idempotency_key).where(
        ~task.c.idempotency_key.startswith("~"), task.c.id > bindparam("last_id")
    ).order_by(task.c.id).limit(500)
    replace = update(task).where(task.c.id == bindparam("row_id")).values(
        idempotency_key=bindparam("stored_key"))
    last_id = ""
    secret = None
    while rows := conn.execute(pending, {"last_id": last_id}).all():
        if secret is None:
            secret = object_map_key()
        conn.execute(replace, [
            {"row_id": task_id, "stored_key": fingerprint(actor_id, key, secret=secret)}
            for task_id, actor_id, key in rows
        ])
        last_id = rows[-1].id


def downgrade():
    if op.get_context().as_sql or op.get_bind().scalar(select(task.c.id).limit(1)) is not None:
        raise RuntimeError("Cannot downgrade revision 0006 with task data because plaintext keys cannot be restored")
