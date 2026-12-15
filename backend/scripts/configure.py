"""Generate local credentials without printing them."""
import os
from pathlib import Path
import secrets
import stat

STAFF_NAMES = ("screener", "screener2", "clinician", "admin")
CREDENTIAL_KEYS = ("POSTGRES_OWNER_PASSWORD", "POSTGRES_APP_PASSWORD", "MINIO_ROOT_PASSWORD",
                   *(f"{name.upper()}_PASSWORD" for name in STAFF_NAMES))


def require_private(path):
    if path.is_symlink():
        raise SystemExit(f"Use a private, non-symlink path for {path.name}")
    if os.name != "nt":
        info = path.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise SystemExit(f"{path.name} must be owned by you and inaccessible to group and others")


def staff_environment():
    env = dict(os.environ)
    file = Path(".env")
    if file.exists():
        require_private(file)
        for line in file.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key in CREDENTIAL_KEYS:
                env.setdefault(key, value.strip())
    return env


def staff_passwords(env, names):
    values = {name: env.get(f"{name.upper()}_PASSWORD") for name in names}
    if any(not password for password in values.values()):
        raise SystemExit("Run python -m scripts.configure or set independent staff passwords")
    return values


def main():
    try:
        fd = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit(".env already exists. Keep it private and update the required variables in place.") from None
    with os.fdopen(fd, "w", encoding="ascii") as output:
        for key in CREDENTIAL_KEYS:
            output.write(f"{key}={secrets.token_hex(24)}\n")
    print("Local credentials generated in .env")


if __name__ == "__main__":
    main()
