param([int]$Port = 8000)

$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv-trocr\Scripts\python.exe'
$backend = Join-Path $PSScriptRoot 'backend'
if (-not $env:MEDSHIELD_TROCR_MODEL_DIR) {
    $env:MEDSHIELD_TROCR_MODEL_DIR = Join-Path $backend 'models\trocr-eaacaf4'
}
if (-not (Test-Path -LiteralPath $python)) { throw 'TrOCR runtime is not installed at .venv-trocr.' }
if (-not (Test-Path -LiteralPath (Join-Path $env:MEDSHIELD_TROCR_MODEL_DIR 'model.safetensors'))) {
    throw 'The local TrOCR model is missing. Provision the pinned checkpoint before starting.'
}
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
if (-not $env:HF_HOME) { $env:HF_HOME = Join-Path $PSScriptRoot '.venv-trocr\hf-cache' }
Push-Location $backend
try {
    & $python -m uvicorn medshield.api.app:app --host 127.0.0.1 --port $Port
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
