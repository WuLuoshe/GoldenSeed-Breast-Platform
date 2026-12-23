param([string]$VenvDir = (Join-Path $PSScriptRoot '.venv'))

$ErrorActionPreference = 'Stop'
$python = Join-Path $VenvDir 'Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    & py -3.13 -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.13 x64 is required to create the environment.' }
}
& $python -m pip install 'torch==2.14.1+cu130' --index-url 'https://download.pytorch.org/whl/cu130'
if ($LASTEXITCODE -ne 0) { throw 'CUDA PyTorch installation failed.' }
& $python -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Inference dependency installation failed.' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Package versions are inconsistent.' }
& $python -c "import torch, openslide, transformers; assert torch.cuda.is_available(), 'NVIDIA CUDA device is unavailable'; print(torch.__version__, torch.cuda.get_device_name(0), openslide.__library_version__, transformers.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Inference environment check failed.' }
