# Start the Vite dev server on http://127.0.0.1:5173
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $root 'frontend')
npm run dev
