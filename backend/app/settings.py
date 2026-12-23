import os
import secrets
from pathlib import Path

def env_int(name, default, minimum=1):
    value = int(os.getenv(name, str(default)))
    if value < minimum:
        raise RuntimeError(f"{name} must be >= {minimum}")
    return value

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./runtime/breastcare.db")
MIGRATION_DATABASE_URL = os.getenv("MIGRATION_DATABASE_URL", DATABASE_URL)
BROKER_URL = os.getenv("BROKER_URL", "redis://redis:6379/0")
RUNTIME = Path(os.getenv("RUNTIME_DIR", "runtime"))
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "filesystem")
PROVIDER = os.getenv("INFERENCE_PROVIDER", "local_stub")
MAX_BYTES = env_int("UPLOAD_MAX_BYTES", 5 * 1024 * 1024)
MAX_CT_BYTES = env_int("CT_UPLOAD_MAX_BYTES", 24 * 1024 * 1024)
CT_DIGESTS = set(os.getenv("APPROVED_CT_ARCHIVE_SHA256", "").lower().split())
UPLOADS_PER_MIN = env_int("UPLOADS_PER_MIN", 10)
TASK_TIMEOUT = env_int("TASK_TIMEOUT_SECONDS", 15)
MAX_RETRIES = env_int("TASK_MAX_RETRIES", 2, 0)
RETRY_DELAY = env_int("TASK_RETRY_DELAY_SECONDS", 2)
AUDIT_YEARS = env_int("AUDIT_RETENTION_YEARS", 3, 3)
def secret(name, fallback=None):
    direct = os.getenv(name)
    if direct:
        return direct
    file = os.getenv(name+"_FILE")
    return Path(file).read_text(encoding="ascii").strip() if file else fallback

JWT_SECRET = secret("JWT_SECRET") or secrets.token_hex(32)
if len(JWT_SECRET.encode()) < 32:
    raise RuntimeError("JWT_SECRET must be at least 32 bytes")
TASKS_PER_ACCOUNT = env_int("TASKS_PER_ACCOUNT", 30)
PUBLIC_DIGESTS = set(os.getenv("APPROVED_PUBLIC_IMAGE_SHA256", "").lower().split())
FOLLOWUP_DAYS = {
    "post_treatment": env_int("POST_TREATMENT_DAYS", 14),
    "surveillance": env_int("SURVEILLANCE_DAYS", 90),
    "recall": env_int("RECALL_DAYS", 180),
}


GENBIO_HE_URL = os.getenv(
    "GENBIO_HE_URL", "http://127.0.0.1:8765" if os.getenv("LOCAL_WORKFLOW_DEMO") == "1" else ""
).strip().rstrip("/")
if GENBIO_HE_URL.lower() in {"disabled", "off"}:
    GENBIO_HE_URL = ""
