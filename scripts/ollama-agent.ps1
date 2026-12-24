[CmdletBinding()]
param(
    [Parameter(Mandatory=$true, Position=0)]
    [ValidateSet('start','stop','status','pull','env')]
    [string]$Command,
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_./:-]*$')]
    [string]$ChatModel = 'qwen2.5:3b',
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_./:-]*$')]
    [string]$EmbeddingModel = 'nomic-embed-text'
)
$ErrorActionPreference = 'Stop'
$endpoint = 'http://127.0.0.1:11434'
if ($Command -eq 'env') {
    $settings = [ordered]@{
        AGENT_LLM_ENABLED = '1'
        AGENT_LLM_BASE_URL = "$endpoint/v1"
        AGENT_LLM_API_KEY = 'ollama'
        AGENT_LLM_MODEL = $ChatModel
        AGENT_KB_LLM_ENABLED = '1'
        AGENT_KB_EMBEDDING_ENABLED = '1'
        AGENT_KB_EMBEDDING_URL = $endpoint
        AGENT_KB_EMBEDDING_MODEL = $EmbeddingModel
    }
    foreach ($key in $settings.Keys) {
        '$env:{0} = ''{1}''' -f $key, $settings[$key]
    }
    return
}

$ollama = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (-not (Test-Path -LiteralPath $ollama -PathType Leaf)) {
    $ollama = (Get-Command ollama -CommandType Application).Source
}
$runtime = Join-Path (Split-Path $PSScriptRoot) 'runtime'
$pidFile = Join-Path $runtime 'ollama-agent.pid'

function Test-OllamaReady {
    try {
        $null = Invoke-RestMethod "$endpoint/api/tags" -TimeoutSec 2
        return $true
    } catch { return $false }
}

function Get-LoadedModels {
    $rows = & $ollama ps
    if ($LASTEXITCODE -ne 0) { throw 'ollama ps failed' }
    foreach ($line in ($rows | Select-Object -Skip 1)) {
        if ($line -match '^\s*([a-zA-Z0-9][a-zA-Z0-9_./:-]*)\s+[0-9a-fA-F]{6,}') { $Matches[1] }
    }
}

function Stop-OwnedServer {
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    $record = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
    $server = Get-Process -Id $record.id -ErrorAction SilentlyContinue
    if ($server -and $server.Path -eq $ollama -and
        $server.StartTime.ToUniversalTime().Ticks.ToString() -eq $record.ticks) {
        Stop-Process -InputObject $server -ErrorAction Stop
        if (-not $server.WaitForExit(5000)) {
            throw "Owned Ollama process $($server.Id) did not exit within 5 seconds"
        }
    }
    Remove-Item -LiteralPath $pidFile
}

$previous = @{}
try {
    foreach ($key in 'OLLAMA_HOST','OLLAMA_KEEP_ALIVE','OLLAMA_NUM_PARALLEL','OLLAMA_MAX_LOADED_MODELS') {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key)
    }
    $env:OLLAMA_HOST = '127.0.0.1:11434'
    $env:OLLAMA_KEEP_ALIVE = '5m'
    $env:OLLAMA_NUM_PARALLEL = '1'
    $env:OLLAMA_MAX_LOADED_MODELS = '1'
    $ready = Test-OllamaReady
    switch ($Command) {
        'start' {
            if ($ready) { 'Ollama already reachable'; return }
            New-Item -ItemType Directory -Path $runtime -Force | Out-Null
            $proc = Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru
            try {
                @{id=$proc.Id; ticks=$proc.StartTime.ToUniversalTime().Ticks.ToString()} |
                    ConvertTo-Json | Set-Content -LiteralPath $pidFile -Encoding ASCII
                for ($i=0; $i -lt 30; $i++) {
                    if ($proc.HasExited) { throw 'Ollama exited during startup' }
                    if (Test-OllamaReady) { 'Ollama ready'; return }
                    Start-Sleep -Milliseconds 500
                }
                throw 'Ollama startup timed out'
            } catch {
                if (-not $proc.HasExited) { Stop-Process -InputObject $proc }
                throw
            }
        }
        'pull' {
            if (-not $ready) { throw 'Run start first' }
            foreach ($model in $ChatModel,$EmbeddingModel) {
                & $ollama pull $model
                if ($LASTEXITCODE -ne 0) { throw "Cannot pull $model" }
            }
        }
        'status' {
            "Reachable: $ready"
            "LLM=$env:AGENT_LLM_ENABLED KB_LLM=$env:AGENT_KB_LLM_ENABLED embeddings=$env:AGENT_KB_EMBEDDING_ENABLED (unset = disabled)"
            if ($ready) {
                (Invoke-RestMethod "$endpoint/api/version" -TimeoutSec 2).version
                & $ollama ps
                if ($LASTEXITCODE -ne 0) { throw 'ollama ps failed' }
            } else { (Get-Item -LiteralPath $ollama).VersionInfo.FileVersion }
            if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
                & nvidia-smi --query-gpu=memory.used,memory.total --format=csv
            }
        }
        'stop' {
            try {
                if ($ready) {
                    $models = @(Get-LoadedModels) + @($ChatModel,$EmbeddingModel,$env:AGENT_LLM_MODEL,$env:AGENT_KB_EMBEDDING_MODEL)
                    foreach ($model in ($models | Where-Object { $_ -and $_ -notmatch '^-' } | Sort-Object -Unique)) {
                        & $ollama stop $model
                        if ($LASTEXITCODE -ne 0) { Write-Warning "Cannot unload $model" }
                    }
                    for ($i=0; $i -lt 20; $i++) {
                        $remaining = @(Get-LoadedModels)
                        if (-not $remaining.Count) { break }
                        Start-Sleep -Milliseconds 500
                    }
                    if ($remaining.Count) { throw "Still loaded: $remaining" }
                    'ollama ps: no loaded models'
                } else { Write-Warning 'Server unreachable; cannot verify model unloading' }
            } finally {
                Stop-OwnedServer
            }
        }
    }
} finally {
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key, $previous[$key])
    }
}
