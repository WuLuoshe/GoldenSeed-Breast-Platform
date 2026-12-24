import os
from pathlib import Path
import shutil
import subprocess

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ollama-agent.ps1"


def test_limits_and_stop():
    source = SCRIPT.read_text(encoding="utf-8")
    for expected in ("OLLAMA_KEEP_ALIVE = '5m'", "OLLAMA_HOST = '127.0.0.1:11434'",
                     "OLLAMA_NUM_PARALLEL = '1'", "OLLAMA_MAX_LOADED_MODELS = '1'",
                     "& $ollama stop $model", "Get-LoadedModels", "StartTime.ToUniversalTime"):
        assert expected in source
    assert "&&" not in source and "||" not in source
    assert not any(line.strip().startswith("$env:AGENT_") for line in source.splitlines())


@pytest.mark.parametrize("model", ["nomic-embed-text", "bge-m3"])
def test_env_without_ollama(tmp_path, model):
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell:
        pytest.skip("PowerShell unavailable")
    result = subprocess.run(
        [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "env",
         "-EmbeddingModel", model], env=dict(os.environ, PATH="", LOCALAPPDATA=str(tmp_path)),
        capture_output=True, text=True, check=True, timeout=15,
    )
    assert result.stdout.splitlines() == [
        "$env:AGENT_LLM_ENABLED = '1'",
        "$env:AGENT_LLM_BASE_URL = 'http://127.0.0.1:11434/v1'",
        "$env:AGENT_LLM_API_KEY = 'ollama'",
        "$env:AGENT_LLM_MODEL = 'qwen2.5:3b'",
        "$env:AGENT_KB_LLM_ENABLED = '1'",
        "$env:AGENT_KB_EMBEDDING_ENABLED = '1'",
        "$env:AGENT_KB_EMBEDDING_URL = 'http://127.0.0.1:11434'",
        f"$env:AGENT_KB_EMBEDDING_MODEL = '{model}'",
    ]


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell CLI stub")
def test_stop_unloads_each_model_and_rechecks(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy(SCRIPT, scripts)
    (tmp_path / "ollama.cmd").write_text(
        """@echo off
echo %*>>calls.txt
if "%1"=="ps" (
  echo NAME ID SIZE
  if not exist checked (
    echo local-a 1234abcd 1GB
    echo local-b 5678ef90 2GB
    echo yes>checked
  )
)
exit /b 0
""", encoding="ascii")
    result = subprocess.run(
        [shutil.which("powershell"), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
         "function Invoke-RestMethod { return 'ok' }; & ./scripts/ollama-agent.ps1 stop"],
        cwd=tmp_path, env=dict(os.environ, PATH=str(tmp_path), LOCALAPPDATA=str(tmp_path),
                               AGENT_LLM_MODEL="", AGENT_KB_EMBEDDING_MODEL=""),
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    calls = (tmp_path / "calls.txt").read_text().splitlines()
    assert calls[0] == calls[-1] == "ps"
    assert set(calls[1:-1]) == {"stop local-a", "stop local-b", "stop qwen2.5:3b", "stop nomic-embed-text"}


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell CLI stub")
def test_stop_cleans_owned_record_on_ps_failure(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy(SCRIPT, scripts)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    record = runtime / "ollama-agent.pid"
    record.write_text('{"id":2147483647,"ticks":"0"}', encoding="ascii")
    (tmp_path / "ollama.cmd").write_text("@echo off\nexit /b 1\n", encoding="ascii")
    result = subprocess.run(
        [shutil.which("powershell"), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
         "function Invoke-RestMethod { return 'ok' }; & ./scripts/ollama-agent.ps1 stop"],
        cwd=tmp_path, env=dict(os.environ, PATH=str(tmp_path), LOCALAPPDATA=str(tmp_path)),
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode != 0
    assert "ollama ps failed" in result.stderr
    assert not record.exists()
