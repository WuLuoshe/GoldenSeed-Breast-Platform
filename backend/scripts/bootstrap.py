"""First boot: create private secrets and separate MinIO buckets."""
import os
from pathlib import Path
import secrets
import time

from app.storage import LANES, MinIO

os.umask(0o077)
for name in ("object-map","jwt"):
    path = Path("/secrets") / name
    if not path.exists():
        pending = path.with_suffix(".tmp")
        pending.write_text(secrets.token_hex(32), encoding="ascii")
        pending.chmod(0o400)
        os.chown(pending,10001,10001)
        pending.replace(path)

client = MinIO().client
for attempt in range(40):
    try:
        for bucket in LANES.values():
            if not client.bucket_exists(bucket):
                client.make_bucket(bucket)
        break
    except Exception:
        if attempt == 39:
            raise
        time.sleep(1)
