"""Run the shared Python API and frontend from a single Windows entry point."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

root = Path(__file__).resolve().parents[1]
backend = root / 'backend'
environment = dict(os.environ)
environment['LOCAL_WORKFLOW_DEMO'] = '1'
for port in (8000, 5173):
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    except OSError as exc:
        raise SystemExit(f"Port {port} unavailable: {exc}") from exc

api = subprocess.Popen([sys.executable, '-m', 'scripts.local', '--watch-parent'], stdin=subprocess.PIPE, cwd=backend, env=environment)
frontend = None
try:
    for attempt in range(60):
        if api.poll() is not None:
            print(f"Backend stopped (exit {api.returncode})", file=sys.stderr)
            raise SystemExit(api.returncode or 1)
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=1) as response:
                if json.load(response).get('status') == 'ok':
                    break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError('Backend did not become ready within one minute.')
    # Check the running API's own database, including partial demo installations.
    subprocess.run([sys.executable, '-m', 'scripts.seed_breast_demo'], cwd=backend, env=environment, check=True)
    frontend = subprocess.Popen(['node', str(root / 'frontend/node_modules/vite/bin/vite.js'), '--host', '127.0.0.1', '--port', '5173', '--strictPort'], cwd=root / 'frontend')
    print('Open http://127.0.0.1:5173/ - keep this window open.', flush=True)
    while api.poll() is None and frontend.poll() is None:
        time.sleep(.5)
    print(f"Service stopped: backend={api.poll()}, frontend={frontend.poll()}", file=sys.stderr)
    raise SystemExit(api.returncode or frontend.returncode or 1)
except subprocess.CalledProcessError as exc:
    print(f"Demo initialization failed (exit {exc.returncode})", file=sys.stderr)
    raise SystemExit(exc.returncode) from exc
except KeyboardInterrupt:
    pass
finally:
    for process in [frontend, api]:
        if process and process.poll() is None:
            if process is api:
                process.stdin.close()  # Let scripts.local clean up its children on Windows.
            else:
                process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
