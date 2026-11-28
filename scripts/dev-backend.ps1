# Start the FastAPI backend on http://127.0.0.1:8000
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = Join-Path $root 'backend'
Set-Location (Join-Path $root 'backend')
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
