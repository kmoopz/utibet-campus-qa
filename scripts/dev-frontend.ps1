# Start the Vite dev server on http://127.0.0.1:5173, proxying API to PyCharm backend 8001.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:VITE_API_TARGET = 'http://127.0.0.1:8001'
Set-Location (Join-Path $root 'frontend')
npm run dev
