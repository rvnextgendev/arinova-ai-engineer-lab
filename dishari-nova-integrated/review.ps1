param([int]$Port=8796,[switch]$SkipInstall)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Port $Port occupied. Use -Port 8797 or stop existing process." }
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python environment creation failed' }
}
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!$SkipInstall) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
}
$env:DISHARI_REVIEW_MODE='1'
$env:DISHARI_GOVERNANCE_ENFORCE='1'
$env:DISHARI_LOCAL_LEARNING='1'
$env:DISHARI_LEARNING_DB=Join-Path $PSScriptRoot 'learning.db'
Write-Host "Open http://127.0.0.1:$Port/review after startup. Ctrl+C to stop."
& $python -m uvicorn factory.app:app --host 127.0.0.1 --port $Port
