param([switch]$SkipBrowser)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$report = [ordered]@{ status='running'; started=(Get-Date).ToString('o'); browser='pending'; audit='pending'; commit=(git rev-parse HEAD | Select-Object -First 1) }
New-Item -ItemType Directory -Force logs | Out-Null
function Save-Report { $report | ConvertTo-Json -Depth 5 | Set-Content logs/validation.json -Encoding UTF8 }
Save-Report
try {
foreach ($file in 'setup.ps1','stop.ps1','validate.ps1') {
    $tokens=$null; $errors=$null
    [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot $file),[ref]$tokens,[ref]$errors) | Out-Null
    if ($errors.Count) { throw ($errors | Out-String) }
}
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE) { throw 'venv failed' }
}
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $python -m pip install -r requirements-e2e.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed' }
& $python -m pytest -v
if ($LASTEXITCODE) { throw 'Regression tests failed' }
# Build into an isolated temporary artifacts directory to avoid running DLL locks.
$artifacts = Join-Path ([System.IO.Path]::GetTempPath()) ("nova-validation-" + [guid]::NewGuid().ToString())
try {
    dotnet build .\examples\employee\Employee.csproj --artifacts-path $artifacts
    if ($LASTEXITCODE) { throw 'Build failed' }
} finally {
    Remove-Item $artifacts -Recurse -Force -ErrorAction SilentlyContinue
}
$audit = dotnet list .\examples\employee\Employee.csproj package --vulnerable --include-transitive --format json
if ($LASTEXITCODE) { throw 'Dependency audit failed' }
$audit | Set-Content logs/dependency-audit.json -Encoding UTF8
$report.audit='completed; inspect dependency-audit.json'
$report.browser='skipped'
if (!$SkipBrowser) {
    & $python -m playwright install chromium
    if ($LASTEXITCODE) { throw 'Browser install failed' }
    & $python e2e/browser_check.py
    if ($LASTEXITCODE) { throw 'Browser checks failed' }
}
if (!$SkipBrowser) { $report.browser='passed' }
$report.status='passed'
Write-Host 'Selected validation checks passed.'
} catch {
    $report.status='failed'
    throw
} finally {
    $report.finished=(Get-Date).ToString('o')
    Save-Report
}
