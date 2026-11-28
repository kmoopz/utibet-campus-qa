# Start the FastAPI backend on http://127.0.0.1:8001 (PyCharm-friendly port).
# Docker Compose already uses 8000/8080 on this machine.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
  throw "Virtualenv not found: $python. Create .venv and install backend/requirements.txt first."
}
$env:PYTHONPATH = Join-Path $root 'backend'
$env:UVICORN_PORT = '8001'
$env:UVICORN_RELOAD = '1'
Set-Location (Join-Path $root 'backend')
& $python run.py
