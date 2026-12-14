"""Run the shared Python API and frontend from a single Windows entry point."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

root = Path(__file__).resolve().parents[1]
backend = root / 'backend'
environment = dict(os.environ)
environment['LOCAL_WORKFLOW_DEMO'] = '1'
api = subprocess.Popen([sys.executable, '-m', 'scripts.local', '--watch-parent'], stdin=subprocess.PIPE, cwd=backend, env=environment)
frontend = None
try:
    for attempt in range(60):
        if api.poll() is not None:
            raise RuntimeError('Backend stopped. Read the error above.')
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=1) as response:
                if json.load(response).get('status') == 'ok':
                    break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError('Backend did not become ready within one minute.')
    # Seed only a fresh database, so demonstrations retain their previous timeline.
    import sqlite3
    database = backend / environment.get('RUNTIME_DIR', 'runtime') / 'breastcare.db'
    with sqlite3.connect(database) as connection:
        count = connection.execute('SELECT COUNT(*) FROM breast_clinical_profile').fetchone()[0]
    if count == 0:
        subprocess.run([sys.executable, '-m', 'scripts.seed_breast_demo'], cwd=backend, check=True)
    frontend = subprocess.Popen(['node', str(root / 'frontend/node_modules/vite/bin/vite.js')], cwd=root / 'frontend')
    print('Open http://127.0.0.1:5173/ - keep this window open.', flush=True)
    while api.poll() is None and frontend.poll() is None:
        time.sleep(.5)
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
