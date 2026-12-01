param([switch]$SkipBrowser)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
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
if (!$SkipBrowser) {
    & $python -m playwright install chromium
    if ($LASTEXITCODE) { throw 'Browser install failed' }
    & $python e2e/browser_check.py
    if ($LASTEXITCODE) { throw 'Browser checks failed' }
}
Write-Host 'Selected validation checks passed.'
