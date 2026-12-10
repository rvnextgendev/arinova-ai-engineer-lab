param([ValidateRange(1,65535)][int]$Port = 8795, [switch]$SkipInstall)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) { throw "Port $Port is occupied by PID $($listener.OwningProcess -join ','). Check active jobs before stopping it, or use -Port 8796." }
$file = Join-Path $env:LOCALAPPDATA 'DishariNova\settings.json'
if (Test-Path $file) {
    $saved = Get-Content $file -Raw | ConvertFrom-Json
    foreach ($key in @('DISHARI_GITHUB_OWNER','OLLAMA_URL','OLLAMA_MODEL')) {
        if (![Environment]::GetEnvironmentVariable($key) -and $saved.$key) {
            [Environment]::SetEnvironmentVariable($key,[string]$saved.$key,'Process')
        }
    }
} else { Write-Warning 'No saved settings. Run .\configure.ps1 -ConfigureOnly to configure GitHub and Ollama.' }
if (!$env:DISHARI_GITHUB_OWNER) { Write-Warning 'GitHub delivery unavailable until owner is configured; local mode remains available.' }
if ($SkipInstall) {
    if (!(Test-Path .venv\Scripts\python.exe)) { throw 'Run start.ps1 without SkipInstall first.' }
    & .\.venv\Scripts\python.exe -m uvicorn factory.app:app --host 127.0.0.1 --port $Port
} else {
    & (Join-Path $PSScriptRoot 'setup.ps1') -Port $Port -SkipConfiguration
}
