param([ValidateRange(1,65535)][int]$Port = 8795, [switch]$ConfigureOnly)
$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:LOCALAPPDATA 'DishariNova'
$file = Join-Path $folder 'settings.json'
$old = @{}
if (Test-Path $file) {
    $saved = Get-Content $file -Raw | ConvertFrom-Json
    foreach ($key in @('DISHARI_GITHUB_OWNER','OLLAMA_URL','OLLAMA_MODEL')) { $old[$key] = $saved.$key }
}
function Ask-Setting($key, $fallback) {
    $default = [Environment]::GetEnvironmentVariable($key)
    if (!$default) { $default = $old[$key] }
    if (!$default) { $default = $fallback }
    $value = Read-Host "$key [$default]"
    if (!$value) { $value = $default }
    return $value.Trim()
}
$owner = Ask-Setting 'DISHARI_GITHUB_OWNER' ''
if ($owner -and $owner -notmatch '^[A-Za-z0-9][A-Za-z0-9-]{0,38}$') { throw 'Invalid GitHub owner' }
$url = Ask-Setting 'OLLAMA_URL' 'http://localhost:11434'
$uri = $null
if (![Uri]::TryCreate($url,[UriKind]::Absolute,[ref]$uri) -or $uri.Scheme -notin @('http','https') -or $uri.UserInfo -or $uri.Query -or $uri.Fragment) { throw 'Invalid Ollama URL' }
$model = Ask-Setting 'OLLAMA_MODEL' 'llama3.2:3b'
New-Item -ItemType Directory -Force $folder | Out-Null
@{DISHARI_GITHUB_OWNER=$owner; OLLAMA_URL=$url.TrimEnd('/'); OLLAMA_MODEL=$model} | ConvertTo-Json | Set-Content -Encoding UTF8 $file
Write-Host "Non-secret settings saved to $file"
if (!$owner) { Write-Warning 'Local generation remains available; GitHub delivery requires an owner.' }
try { Invoke-RestMethod ($url.TrimEnd('/') + '/api/tags') -TimeoutSec 5 | Out-Null; Write-Host 'Ollama reachable' } catch { Write-Warning 'Ollama not reachable; start it before generation.' }
if (Get-Command docker -ErrorAction SilentlyContinue) { docker info --format '{{.ServerVersion}}'; if ($LASTEXITCODE -ne 0) { Write-Warning 'Docker not ready' } } else { Write-Warning 'Docker not installed' }
if (!$ConfigureOnly) { & (Join-Path $PSScriptRoot 'start.ps1') -Port $Port }
