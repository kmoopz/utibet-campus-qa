# Run backend tests and a production frontend build.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = Join-Path $root 'backend'
Push-Location (Join-Path $root 'backend')
try {
  python -m pytest -q -p no:cacheprovider -p no:tmpdir
} finally {
  Pop-Location
}
Push-Location (Join-Path $root 'frontend')
try {
  npm run build
} finally {
  Pop-Location
}
Write-Host 'Backend tests and frontend build completed.'
