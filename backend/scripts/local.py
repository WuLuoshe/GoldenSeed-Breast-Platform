"""Start a loopback API plus a separate polling worker (no Docker)."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

from scripts.configure import STAFF_NAMES, require_private, staff_environment, staff_passwords

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    root = Path(os.getenv("RUNTIME_DIR","runtime"))
    if os.name != "nt":
        os.umask(0o077)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    require_private(root)
    env = staff_environment()
    env.setdefault('LOCAL_WORKFLOW_DEMO', '1')
    if env['LOCAL_WORKFLOW_DEMO'] == '1':
        # Only the local demo discovers the public sample library next to the checkout.
        env.setdefault("WSI_DATA_DIR", str(Path(__file__).resolve().parents[3] / "datasets-public"))
        print("Local WSI directory:", env["WSI_DATA_DIR"] or "(disabled)", flush=True)
    staff_passwords(env, STAFF_NAMES)
    for var,filename in (("OBJECT_MAP_KEY","object-map"),("JWT_SECRET","jwt")):
        file = root / filename
        if not file.exists():
            with file.open("x", encoding="ascii") as f:
                f.write(secrets.token_hex(32))
        require_private(file)
        env.setdefault(var,file.read_text(encoding="ascii").strip())
    env.setdefault("DATABASE_URL","sqlite+aiosqlite:///"+(root/"breastcare.db").resolve().as_posix())
    subprocess.run([sys.executable,"-m","alembic","upgrade","head"],env=env,check=True)
    worker = subprocess.Popen([sys.executable,"-m","app.worker"],env=env)
    api = subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1",
                            "--port",str(args.port),"--loop","app.event_loop:new_loop",
                            "--no-access-log","--no-proxy-headers"],env=env)
    try:
        while worker.poll() is None and api.poll() is None:
            time.sleep(.25)
        raise SystemExit(worker.returncode or api.returncode or 1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in (worker,api):
            if p.poll() is None:
                p.terminate()
            p.wait(timeout=10)

if __name__ == "__main__":
    main()
