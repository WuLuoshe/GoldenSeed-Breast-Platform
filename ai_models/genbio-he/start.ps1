param(
    [ValidateRange(1,65535)][int]$Port = 8765,
    [string]$SlidesDir = (Join-Path $PSScriptRoot 'slides'),
    [string]$CacheDir = (Join-Path $PSScriptRoot 'runtime/cache'),
    [string]$Python = (Join-Path $PSScriptRoot '.venv/Scripts/python.exe')
)

$ErrorActionPreference = 'Stop'
$pythonPath = (Resolve-Path -LiteralPath $Python).Path
if (-not (Test-Path -LiteralPath $SlidesDir -PathType Container)) {
    New-Item -ItemType Directory -Path $SlidesDir -Force | Out-Null
}
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is already in use. Select a different port."
}

$arguments = @(
    '-u', (Join-Path $PSScriptRoot 'scripts/genbio_inference.py'),
    '--port', $Port, '--slides-dir', (Resolve-Path -LiteralPath $SlidesDir).Path,
    '--cache-dir', $CacheDir, '--encoder-dir', (Join-Path $PSScriptRoot 'models/genbio-pathfm'),
    '--weights-dir', (Join-Path $PSScriptRoot 'weights/c16_c17'),
    '--quick-reference-weights', (Join-Path $PSScriptRoot 'weights/reference_a'),
    '--confidence-model', (Join-Path $PSScriptRoot 'weights/release_config.json')
)
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $pythonPath @arguments
if ($LASTEXITCODE -ne 0) { throw "Inference exited with code $LASTEXITCODE." }
