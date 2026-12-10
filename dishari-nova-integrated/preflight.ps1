$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Check-Native($Name, [scriptblock]$Action) {
    Write-Host "Checking $Name..."
    & $Action
    if ($LASTEXITCODE -ne 0) { throw "$Name failed (exit $LASTEXITCODE)" }
}
Check-Native 'Python 3.11' { py -3.11 --version }
Check-Native 'Git' { git --version }
Check-Native 'Docker' { docker info --format '{{.ServerVersion}}' }
$image = if ($env:DISHARI_OPENHANDS_IMAGE) { $env:DISHARI_OPENHANDS_IMAGE } else { 'arinova-openhands-worker' }
$model = if ($env:DISHARI_CODEGEN_MODEL) { $env:DISHARI_CODEGEN_MODEL } else { 'qwen2.5-coder:7b' }
Check-Native 'Worker SDK and Docker-to-Ollama connectivity' {
    docker run --rm --entrypoint python $image -c "import sys,json,urllib.request; from openhands.sdk import LLM,Agent,Conversation,Tool; from openhands.tools.terminal import TerminalTool; from openhands.tools.file_editor import FileEditorTool; models=json.load(urllib.request.urlopen('http://host.docker.internal:11434/api/tags',timeout=10)); assert sys.argv[1] in [m['name'] for m in models['models']], 'Model missing'; print('SDK imports and model availability OK')" $model
}
if ($env:DISHARI_GITHUB_OWNER) {
    Check-Native 'GitHub authentication' { gh auth status }
    Check-Native 'Git identity name' { git config user.name }
    Check-Native 'Git identity email' { git config user.email }
} else { Write-Warning 'DISHARI_GITHUB_OWNER unset; Git delivery unavailable' }
if (!(Test-Path .venv\Scripts\python.exe)) {
    Check-Native 'Virtual environment' { py -3.11 -m venv .venv }
}
Check-Native 'Dependencies' { & .\.venv\Scripts\python.exe -m pip install -r requirements.txt }
Check-Native 'Automated tests' { & .\.venv\Scripts\python.exe -m pytest -v }
Write-Host 'Preflight passed. Real generation and remote delivery still require a smoke test.' -ForegroundColor Green
