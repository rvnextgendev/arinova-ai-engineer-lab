$ErrorActionPreference = 'Stop'
$state = Join-Path $PSScriptRoot 'logs\services.json'
if (!(Test-Path $state)) { Write-Host 'No recorded services.'; return }
foreach ($entry in @(Get-Content $state -Raw | ConvertFrom-Json)) {
    $p = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
    if (!$p) { continue }
    if ($p.StartTime.ToUniversalTime().Ticks.ToString() -ne $entry.started -or !$entry.executable -or $p.Path -ne $entry.executable) {
        Write-Warning "Skipping PID $($entry.id): identity mismatch"
        continue
    }
    Stop-Process -Id $p.Id -ErrorAction Stop
    $p.WaitForExit(5000) | Out-Null
}
Write-Host 'Recorded service shutdown requested. Check ports before restarting.'
