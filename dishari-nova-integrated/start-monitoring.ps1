param([switch]$StartFactory, [ValidateRange(1, 65535)][int]$Port = 8795)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path .env)) {
    throw 'Copy .env.example to .env and set strong local-only POSTGRES_PASSWORD and GRAFANA_PASSWORD values. Do not commit .env.'
}
$grafanaPassword = $env:GRAFANA_PASSWORD
if (!$grafanaPassword) {
    $entry = Get-Content .env | Where-Object { $_ -match '^\s*GRAFANA_PASSWORD\s*=' } | Select-Object -Last 1
    if ($entry) { $grafanaPassword = ($entry -split '=',2)[1].Trim().Trim('"').Trim("'") }
}
if (!$grafanaPassword -or $grafanaPassword.Length -lt 12 -or $grafanaPassword -eq 'replace-with-local-password') {
    throw 'Set a strong GRAFANA_PASSWORD (at least 12 characters) before starting monitoring.'
}
Remove-Variable grafanaPassword -ErrorAction SilentlyContinue
docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker daemon is unavailable. Start Docker Desktop before retrying.' }
docker compose --profile monitoring config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Monitoring configuration is invalid.' }
docker compose --profile monitoring up -d
if ($LASTEXITCODE -ne 0) { throw 'Monitoring startup failed; inspect docker compose --profile monitoring logs.' }
$env:DISHARI_MONITORING = '1'
$env:DISHARI_REVIEW_MODE = '1'
if (!$env:DISHARI_DEMO_LOGIN) { $env:DISHARI_DEMO_LOGIN = '1' }
Write-Host 'Monitoring containers requested. Check readiness in Observability & Cost Intelligence.'
Write-Host 'Grafana: http://127.0.0.1:3001 (admin / configured GRAFANA_PASSWORD)'
Write-Host 'Telemetry will begin exporting when the local factory starts with DISHARI_MONITORING=1.'
if ($StartFactory) {
    & (Join-Path $PSScriptRoot 'start.ps1') -SkipInstall -Port $Port
}
