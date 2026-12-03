# Architect Studio A-Z baseline

Windows PowerShell, from repository root:

```powershell
python -m pip install -r architect_az/requirements.txt
$env:STUDIO_TOKEN = [guid]::NewGuid().ToString()
Write-Host $env:STUDIO_TOKEN
python -m uvicorn architect_az.app:app --host 127.0.0.1 --port 8795
```
Open http://127.0.0.1:8795 and paste token. Create each project, advance each stage, approve at gates, copy run ID to resume after restart. Evidence is stored in local-data. Git must be installed.

Scope: local single-user sequential prototype, SQLite persistence, fixed Python templates, actual pytest and local Git commits. No real OpenHands, MCP, LLM judge, remote push, PostgreSQL, distributed recovery, tenant isolation or OpenTelemetry yet. No production use. Do not enter confidential data. The HR example is extractive keyword matching, not LLM RAG; the leave example is a Python business function, not .NET/Angular. Integration execution not yet verified.
