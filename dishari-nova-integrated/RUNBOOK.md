# Dishari Nova Windows runbook

## 1. Prerequisites
Check git --version, py -3.11 --version, dotnet --list-sdks, docker compose version, ollama --version. Python and Git are required; .NET 8 SDK is required for the employee sample. Docker and Ollama are optional.

## 2. Checkout
```powershell
cd C:\Users\RajeshDas\source\arinova-ai-engineer-lab
git status
git fetch origin
git switch feature/dishari-nova-integrated
git pull --ff-only origin feature/dishari-nova-integrated
cd dishari-nova-integrated
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
Keep terminal open. Browse http://localhost:8795 and http://localhost:8795/docs. If branch switching fails due to local changes, commit or stash them deliberately before retrying.

## 3. Non-AI application
In a second terminal, from dishari-nova-integrated:
```powershell
dotnet run --project examples/employee/Employee.csproj
```
Browse http://localhost:5080, add an employee and refresh. This sample supports create/list.

## 4. AI assistant
In the dashboard select AI Assistant. Upload samples/hr-policy.txt. Choose extractive and lexical, ask "How many annual leave days?" Expect evidence containing 20 days. Repeat with CSV and local hybrid. For Ollama run ollama list and ollama pull llama3.2; ensure Ollama is running (ollama serve only if not already running). Select ollama in the UI and ask again. Model errors return HTTP 503; switch back to extractive.

## 5. Engineering scenarios
In Engineering, enter a name, scenario and requirements. Create plan, approve, select local and run approved checks. Create a fresh project for each scenario.
- Traditional: Employee Management; create and list employees. Expected database smoke check.
- Legacy: Legacy HR; inventory .NET sources. Expected project/source checks, not actual migration.
- AI: HR Policy Assistant; retrieve policy evidence. Expected ingestion and hybrid checks.
- Upgrade: HR multi-format; extend TXT to CSV/XLSX. Expected three format checks.
Use dry_run on a fresh approved project to validate planning without execution. Reject a separate project and verify execution is blocked. Overview refresh shows projects; Swagger GET /api/studio/projects/{id}/events shows audit history.

## 6. Optional infrastructure
Start Docker Desktop. Copy .env.example to .env if it does not exist and replace both placeholder passwords. Never commit .env.
```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
docker compose --profile data up -d postgres
docker compose --profile monitoring up -d grafana
docker compose ps
```
Postgres localhost:5433, Grafana http://localhost:3001 (admin / configured password). Neither is connected to application runtime. Use existing host Ollama to avoid port conflict.

## 7. Tests
From the project directory in another terminal:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
dotnet build examples/employee/Employee.csproj
```
CI: https://github.com/rvnextgendev/arinova-ai-engineer-lab/actions
The current branch includes ten pytest cases; execution of this branch has not been independently verified.

## 8. Troubleshooting and shutdown
For port conflicts inspect Get-NetTCPConnection -LocalPort 8795 -State Listen and identify OwningProcess using Get-Process -Id <PID>. Stop only your own known service. Alternatively start .\.venv\Scripts\python.exe -m uvicorn factory.app:app --host 127.0.0.1 --port 8796.
For missing packages rerun setup. For Ollama check Invoke-RestMethod http://localhost:11434/api/tags. For API errors use Swagger and terminal logs. Ctrl+C stops Python and .NET servers. docker compose --profile data --profile monitoring down stops optional services without deleting volumes.
Local demo only: no production authentication, real migration, autonomous code generation or deployment. Backstage, Kestra, OpenHands, LangGraph, MCP, Deep Agents, Keycloak and OPA pending. Use synthetic data only.
