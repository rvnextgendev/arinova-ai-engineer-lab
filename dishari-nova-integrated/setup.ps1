param([ValidateRange(1,65535)][int]$Port = 8795, [switch]$SkipConfiguration)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!$SkipConfiguration) {
    & (Join-Path $PSScriptRoot 'configure.ps1') -ConfigureOnly
    & (Join-Path $PSScriptRoot 'start.ps1') -Port $Port
    return
}
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
}
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'install failed' }
# Start the existing Non-AI sample without changing the factory UI.
$employee = Join-Path $PSScriptRoot 'examples\employee\Employee.csproj'
$worker = $null
if (Get-Command dotnet -ErrorAction SilentlyContinue) {
    if (!(Get-NetTCPConnection -LocalPort 5080 -State Listen -ErrorAction SilentlyContinue)) {
        $worker = Start-Process dotnet -ArgumentList @('run','--project',('"' + $employee + '"')) -WorkingDirectory (Split-Path $employee) -PassThru
        Write-Host 'Employee sample starting at http://localhost:5080 (check its console for build errors).'
    } else { Write-Warning 'Port 5080 already occupied; verify the existing service is Employee Management.' }
} else { Write-Warning 'Install .NET SDK and ASP.NET Core runtime to run the Non-AI sample.' }
& .\.venv\Scripts\python.exe -m uvicorn factory.app:app --host 127.0.0.1 --port $Port
