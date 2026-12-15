"""Start a loopback API plus a separate polling worker (no Docker)."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
import socket
import threading

from scripts.configure import STAFF_NAMES, require_private, staff_environment, staff_passwords

def start_genbio(env, root):
    if (env.get("LOCAL_WORKFLOW_DEMO") != "1" or env.get("GENBIO_HE_AUTOSTART") == "0"
            or env.get("GENBIO_HE_URL", "http://127.0.0.1:8765").strip().rstrip("/") != "http://127.0.0.1:8765"):
        return None
    model = Path(__file__).resolve().parents[2] / "ai_models/genbio-he"
    python = model / ".venv/Scripts/python.exe"
    script = model / "scripts/genbio_inference.py"
    encoder = model / "models/genbio-pathfm"
    weights = model / "weights"
    slides = Path(env.get("WSI_DATA_DIR", "")) / "CAMELYON"
    weights_ready = all(
        (weights / group / f"s{seed}.pt").is_file()
        for group in ("c16_c17", "reference_a")
        for seed in (0, 1, 2)
    )
    encoder_ready = (
        (encoder / "config.json").is_file()
        and (encoder / "configuration_genbio_pathfm.py").is_file()
        and (encoder / "modeling_genbio_pathfm.py").is_file()
        and (encoder / "model.safetensors").is_file()
        and (encoder / "model.safetensors").stat().st_size > 0
    )
    if not (env.get("WSI_DATA_DIR") and slides.is_dir() and python.is_file() and script.is_file()
            and encoder_ready and (weights / "release_config.json").is_file() and weights_ready):
        print("GenBio skipped: missing environment, weights or CAMELYON slides.", flush=True)
        return None
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 8765))
        with (root / "genbio.log").open("ab") as log_file:
            return subprocess.Popen([
                python, "-B", "-u", script, "--port", "8765", "--slides-dir", slides.resolve(),
                "--cache-dir", (root / "genbio-cache").resolve(), "--encoder-dir", encoder,
                "--weights-dir", weights / "c16_c17", "--quick-reference-weights", weights / "reference_a",
                "--confidence-model", weights / "release_config.json",
            ], env=dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"), stdin=subprocess.DEVNULL,
               stderr=log_file)
    except OSError:
        print("GenBio skipped: port occupied or model process unavailable.", flush=True)
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--watch-parent", action="store_true")
    args = parser.parse_args()
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", args.port))
    except OSError as exc:
        raise SystemExit(f"Backend port {args.port} unavailable: {exc}") from exc
    stopped = threading.Event()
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
    subprocess.run([sys.executable,"-m","alembic","upgrade","head"],env=env,check=True,stdin=subprocess.DEVNULL)
    worker = api = model = None
    try:
        worker = subprocess.Popen([sys.executable,"-m","app.worker"],env=env,stdin=subprocess.DEVNULL)
        api = subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1",
                                "--port",str(args.port),"--loop","app.event_loop:new_loop",
                                "--no-access-log","--no-proxy-headers"],env=env,stdin=subprocess.DEVNULL)
        model = start_genbio(env, root)
        if args.watch_parent:
            def watch_parent():
                os.read(sys.stdin.fileno(), 1)
                stopped.set()
            threading.Thread(target=watch_parent, daemon=True).start()
        while worker.poll() is None and api.poll() is None:
            if model is not None and model.poll() is not None:
                print(f"GenBio stopped (exit {model.returncode}). Check model dependencies and weights.", flush=True)
                model = None
            if stopped.wait(.25):
                return
        code = worker.returncode or api.returncode or 1
        print(f"Backend stopped: worker={worker.returncode}, api={api.returncode}", file=sys.stderr)
        raise SystemExit(code)
    except KeyboardInterrupt:
        pass
    finally:
        for p in (model, worker, api):
            if p is None:
                continue
            if p.poll() is None:
                p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(f"Database migration failed (exit {exc.returncode})", file=sys.stderr)
        raise SystemExit(exc.returncode) from exc
