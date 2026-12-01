param([switch]$NoBrowser, [switch]$Restart, [switch]$Status)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$root = $PSScriptRoot
$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$children = @()
$state = Join-Path $logs 'services.json'
if ($Status) {
    foreach ($port in 8795,5080,11434,5433) {
        Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object LocalPort,OwningProcess
    }
    return
}
if ($Restart) { & (Join-Path $root 'stop.ps1') }
function Save-State {
    @($children | ForEach-Object { @{id=$_.Id; started=$_.StartTime.ToUniversalTime().Ticks.ToString(); executable=$_.Path} }) | ConvertTo-Json | Set-Content $state
}
function Assert-FreePort([int]$Port) {
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $Port is occupied. Stop the existing service before restarting."
    }
}
function Wait-Ready($Process, [string]$Url, [string]$Name) {
    for ($i=0; $i -lt 60; $i++) {
        $Process.Refresh()
        if ($Process.HasExited) { throw "$Name exited. Inspect $logs." }
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { Write-Host "$Name ready: $Url"; return }
        } catch { }
        Start-Sleep -Seconds 1
    }
    throw "$Name readiness timeout. Inspect $logs."
}
try {
    Assert-FreePort 8795
    Assert-FreePort 5080
    Get-Command dotnet -ErrorAction Stop | Out-Null
    [xml]$project = Get-Content .\examples\employee\Employee.csproj -Raw
    $framework = [string]$project.Project.PropertyGroup.TargetFramework
    if ($framework -notmatch '^net(\d+)\.\d+
    if (!(Test-Path .venv\Scripts\python.exe)) {
        py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
    }
    $python = Join-Path $root '.venv\Scripts\python.exe'
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
    dotnet build .\examples\employee\Employee.csproj
    if ($LASTEXITCODE -ne 0) { throw '.NET build failed' }
    $api = Start-Process -FilePath $python -ArgumentList '-m uvicorn factory.app:app --host 127.0.0.1 --port 8795' -WorkingDirectory $root -RedirectStandardOutput "$logs\factory.out.log" -RedirectStandardError "$logs\factory.err.log" -PassThru -NoNewWindow
    $children += $api
    Save-State
    $employee = Start-Process -FilePath (Get-Command dotnet).Source -ArgumentList 'Employee.dll' -WorkingDirectory (Join-Path $root "examples\employee\bin\Debug\$framework") -RedirectStandardOutput "$logs\employee.out.log" -RedirectStandardError "$logs\employee.err.log" -PassThru -NoNewWindow
    $children += $employee
    Save-State
    Wait-Ready $api 'http://127.0.0.1:8795/api/providers' 'Factory'
    Wait-Ready $employee 'http://localhost:5080/api/employees' 'Employee Management'
    Write-Host 'Both services ready. Ctrl+C to stop. Logs:' $logs
    if (!$NoBrowser) { Start-Process 'http://localhost:8795' }
    while ($true) {
        foreach ($p in $children) {
            $p.Refresh()
            if ($p.HasExited) { throw "Service process $($p.Id) exited. Inspect logs." }
        }
        Start-Sleep -Seconds 2
    }
} finally {
    foreach ($p in $children) {
        if (!$p.HasExited) { Stop-Process -Id $p.Id -ErrorAction SilentlyContinue }
    }
}
) { throw "Unsupported sample target: $framework" }
    $major = [int]$Matches[1]
    $compatible = @(dotnet --list-sdks | Where-Object { $_ -match '^(\d+)\.' -and [int]$Matches[1] -ge $major })
    if (!$compatible.Count) { throw "Compatible SDK required for $framework" }
    foreach ($runtime in 'Microsoft.NETCore.App','Microsoft.AspNetCore.App') {
        if (!(dotnet --list-runtimes | Where-Object { $_ -match "^$([regex]::Escape($runtime)) $major\." })) { throw "Missing $runtime runtime for $framework" }
    }
    if (!(Test-Path .venv\Scripts\python.exe)) {
        py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
    }
    $python = Join-Path $root '.venv\Scripts\python.exe'
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
    dotnet build .\examples\employee\Employee.csproj
    if ($LASTEXITCODE -ne 0) { throw '.NET build failed' }
    $api = Start-Process -FilePath $python -ArgumentList '-m uvicorn factory.app:app --host 127.0.0.1 --port 8795' -WorkingDirectory $root -RedirectStandardOutput "$logs\factory.out.log" -RedirectStandardError "$logs\factory.err.log" -PassThru -NoNewWindow
    $children += $api
    $employee = Start-Process -FilePath (Get-Command dotnet).Source -ArgumentList 'Employee.dll' -WorkingDirectory (Join-Path $root 'examples\employee\bin\Debug\net10.0') -RedirectStandardOutput "$logs\employee.out.log" -RedirectStandardError "$logs\employee.err.log" -PassThru -NoNewWindow
    $children += $employee
    Wait-Ready $api 'http://127.0.0.1:8795/api/providers' 'Factory'
    Wait-Ready $employee 'http://localhost:5080/api/employees' 'Employee Management'
    Write-Host 'Both services ready. Ctrl+C to stop. Logs:' $logs
    if (!$NoBrowser) { Start-Process 'http://localhost:8795' }
    while ($true) {
        foreach ($p in $children) {
            $p.Refresh()
            if ($p.HasExited) { throw "Service process $($p.Id) exited. Inspect logs." }
        }
        Start-Sleep -Seconds 2
    }
} finally {
    foreach ($p in $children) {
        if (!$p.HasExited) { Stop-Process -Id $p.Id -ErrorAction SilentlyContinue }
    }
}
