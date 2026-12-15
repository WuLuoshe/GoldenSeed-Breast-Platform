"""CT replay identity and indexes for bounded quotas."""
from sqlalchemy import Column, Index, MetaData, String

from .schema_v1 import ts
from .schema_v4 import schema as previous_schema

schema = MetaData()
for table in previous_schema.sorted_tables:
    table.to_metadata(schema)

ct_study = schema.tables["ct_study"]
ct_study.append_column(Column("archive_sha256", String(64)))
CT_IDENTITY = ("encounter_id", "consent_id", "archive_sha256")
Index("uq_ct_study_archive", *(ct_study.c[name] for name in CT_IDENTITY), unique=True)
Index("ix_upload_quota_minute", schema.tables["upload_quota"].c.minute)
task = schema.tables["ai_task"]
task.append_column(ts("dispatch_after"))
Index("ix_ai_task_requester_status", task.c.requested_by, task.c.status)
