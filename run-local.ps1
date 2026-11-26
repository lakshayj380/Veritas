$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'backend'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$envFile = Join-Path $PSScriptRoot '.env.local'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Python virtual environment not found at .venv. Set up the project first.'
}
$serverArgs = @('-m', 'uvicorn', 'medshield.api.app:app', '--host', '127.0.0.1', '--port', '8000')
if (Test-Path -LiteralPath $envFile) {
    $serverArgs += @('--env-file', $envFile)
}
Push-Location $backend
try {
    & $python @serverArgs
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
