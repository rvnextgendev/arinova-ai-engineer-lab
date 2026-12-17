# Dishari Nova Software Factory
*Windows local demo | Setup, role-based operation and acceptance guide*

**Branch:** `integration/nova-v07`  
**Application baseline:** `08b252a` (interactive login, observability and existing integration features)  
**Guide date:** 16 December 2026

## 1. Start here: what to demonstrate

This is the consolidated local Software Factory. One browser dashboard provides requirement review, approved execution, job tracking, engineering intelligence, agent/skill studios, and delivery/observability features. No separate Architect Studio instance is needed for the integrated pilot.

**Recommended first demonstration:** Follow the [local verification guide](docs/LOCAL-VERIFICATION.md) for the guided calculator lifecycle (PM, developer, engineering, QA, security, product owner and release). Complete the local-only run before enabling real draft PR publication.

| Choose your demonstration | What you need |
| --- | --- |
| Login, roles, offline AI Assistant, engineering plans | Python, Git, the unified factory |
| Employee Management sample | Above + .NET 10 SDK/runtime |
| Live Python code generation / Ollama inference | Above + running Ollama, Docker Desktop and worker image |
| Grafana and real telemetry dashboards | Docker monitoring stack + running factory |
| GitHub issue intake or code delivery | Authorised GitHub access, CLI authentication, dedicated demo target |

**Process to demonstrate:** Requirement → RTF draft → Human review and approval → Preflight → Generate → Validate → Optional approved Git delivery → Job history and observability.

**Access boundary:** Admin performs requirement preparation, job execution and review assignment. Human Control Center enforces actual assigned-role review decisions, while other studios remain authorized previews or permitted read-only observability; DevOps/release simulations are interactive only. This is local demo role login, not enterprise project/tenant authorization.

**Keep it local:** Use synthetic requirements and test repositories only. These generic demo credentials, SQLite sessions, containers and local monitoring services are not a production security/tenant boundary. Do not expose ports to a network or put customer data or secrets into prompts.

### Navigate the unified workspace

- **My Workspace:** sign in with your assigned role and find prioritized, pinned and recently opened studios.
- **Mission Control:** browse the existing studios by requirement, development, validation, delivery and operations. Administrators can select a live job, open archived history, see recorded stage/evidence and open its Requirement Approval & Execution details. The active-job count reflects the current process; pending approvals are counted from persisted drafts. Archived data never represents a running job after restart.
- **All Studios:** find every studio already authorized for the account. Expand collapsed groups, or press Ctrl+K and search by studio name. Press Escape to clear the search. Star a studio to pin it; collapse/expand the sidebar for more screen space.
- **Service readiness:** administrators and roles already granted health access can request real API, Docker and Ollama checks. Until checked, or if unreachable, their state is explicitly unknown or unavailable.

New accounts start in My Workspace. Mode, pins and recent studios are remembered locally for each account. Role restrictions, approval gates and deployment simulation behavior are unchanged. The printable PDF predates this navigation refresh; use this section for the new sidebar.

## 2. Get the correct branch

Use Windows PowerShell in a terminal. The repository is:

`https://github.com/rvnextgendev/arinova-ai-engineer-lab.git`

**New machine: clone once** (authenticate to GitHub first if access is restricted).

```powershell
New-Item -ItemType Directory -Force "$HOME\source" | Out-Null
cd $HOME\source
git clone --branch integration/nova-v07 `
  https://github.com/rvnextgendev/arinova-ai-engineer-lab.git `
  arinova-v07-unified
cd arinova-v07-unified
git branch --show-current
git log -1 --oneline
cd dishari-nova-integrated
```

**Existing installation:** Open the worktree that already has `integration/nova-v07` checked out; the earlier example was `C:\Users\RajeshDas\source\arinova-v07-unified`.

```powershell
cd "$HOME\source\arinova-v07-unified"
git status --short
git branch --show-current
# Continue only on integration/nova-v07, with work safely saved.
git pull --ff-only origin integration/nova-v07
git log -1 --oneline
cd dishari-nova-integrated
Test-Path .\start-monitoring.ps1
```

Proceed with pull only when the current branch is `integration/nova-v07` and your changes are safely committed/stashed. The final command should return `True`.

**If Git says the branch is already used by another worktree:** Run `git worktree list` and use the displayed path for `integration/nova-v07`. Do not force checkout or reset. Do not enter `dishari-nova-integrated` twice.

| Branch | Usage |
| --- | --- |
| integration/nova-v07 | Current unified demo, including additive V0.8 observability and role login |
| feature/nova-sprint1-foundation | Older foundation work; do not use for this guide |
| feature/dishari-nova-integrated | Earlier integrated branch; may not contain the latest monitoring or login updates |

After any update, record the current commit. This guide uses the application baseline above, not a promise that every future commit is identical.

## 3. First-time setup and launch

Install Git, Python 3.11 with the Windows `py` launcher. Install .NET 10 only if running Employee Management; Docker Desktop and Ollama are needed for live generation and monitoring. GitHub CLI (`gh`) is optional until GitHub delivery. Internet/package access is needed during initial setup.

```powershell
git --version
py -3.11 --version
# Optional checks for chosen scenarios
dotnet --list-sdks
docker version --format '{{.Server.Version}}'
ollama list
gh --version
```

From the **dishari-nova-integrated** directory, prepare Python:

```powershell
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The commands use the virtual environment directly; activation is not required. If PowerShell blocks a local script, inspect it and, if your organisation permits, set policy only for this terminal: `Set-ExecutionPolicy -Scope Process RemoteSigned`.

**A. Fast start (factory only, no monitoring containers)**

```powershell
$env:DISHARI_DEMO_LOGIN = "1"
$env:DISHARI_REVIEW_MODE = "1"
Remove-Item Env:DISHARI_MONITORING -ErrorAction SilentlyContinue
.\start.ps1 -SkipInstall
```

Open [http://127.0.0.1:8795/login](http://127.0.0.1:8795/login). Enter **admin / admin**. The interactive button shows Signing in and then opens the workspace. Keep the PowerShell terminal running.

**B. Full factory + .NET Employee Management (without monitoring)**

```powershell
$env:DISHARI_DEMO_LOGIN = "1"
$env:DISHARI_REVIEW_MODE = "1"
.\start.ps1
```

This calls the unified setup, installs dependencies, builds the .NET 10 sample and starts both services. Open the factory at 8795 and Employee Management at [http://localhost:5080](http://localhost:5080). Stop the first launcher before using a different launch option.

**Daily restart:** Stop with Ctrl+C after jobs finish, then run the appropriate launcher again from the same folder. Do not reinstall Python on every run. The next chapter adds the monitoring and generation prerequisites.

## 4. Set up live generation and monitoring

**Ollama and Docker worker.** Start Docker Desktop (Linux container mode) and the local Ollama service. Do not run a duplicate Ollama container on port 11434.

```powershell
docker version --format '{{.Server.Version}}'
ollama pull llama3.2:3b
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/tags
.\configure.ps1 -ConfigureOnly
```

At the configuration prompts enter your GitHub owner (leave blank for local-only), Ollama URL `http://localhost:11434`, and model `llama3.2:3b`. These non-secret settings are stored in `%LOCALAPPDATA%\DishariNova\settings.json`.

**Worker image:** Existing installations normally have `arinova-openhands-worker`. Check with `docker image inspect arinova-openhands-worker`. The branch does not supply its OpenHands Dockerfile. For a clean machine's **Direct-only Python demo**, use the plain Python image, since Direct generation and validation use the standard library; this alternative still requires local validation.

```powershell
docker pull python:3.11-slim
$env:DISHARI_OPENHANDS_IMAGE = "python:3.11-slim"
$env:DISHARI_CODEGEN_MODEL = "llama3.2:3b"
# Check that the container can reach the host Ollama service.
$probe = "import urllib.request as u; " +
 "print(u.urlopen('http://host.docker.internal:11434/api/tags',timeout=10).status)"
docker run --rm python:3.11-slim python -c $probe
```

Expect HTTP status 200. If it fails, check Docker Desktop/Ollama connectivity before submitting a real job. The standalone preflight.ps1 checks OpenHands SDK imports, so it is not suitable for the plain Direct-only image.

Use Engine=direct and Project mode=local. This image does not include OpenHands. Its name is an override for the shared generation/evaluation image. Direct may attempt fallback if it fails; do not assume other engines work without their own images. See the advanced section for optional engines.

**Monitoring stack:** In the same terminal, set local secrets before starting Docker services.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set both POSTGRES_PASSWORD and GRAFANA_PASSWORD to strong unique local values (Grafana password at least 12 characters); save and close. Never commit .env. Then:

```powershell
$env:DISHARI_DEMO_LOGIN = "1"
$env:DISHARI_REVIEW_MODE = "1"
.\start-monitoring.ps1 -StartFactory
```

This requests all monitoring containers and starts the Python factory. To include Employee Management, instead run ` .\start-monitoring.ps1` without StartFactory, followed by ` .\start.ps1` in the same terminal (with .NET 10 installed).

Open the factory at 8795; open [Grafana](http://127.0.0.1:3001) using **admin / your GRAFANA_PASSWORD**, not the factory's admin password. Wait for services to become ready; check `docker compose --profile monitoring ps`.

## 5. Login as each role and verify permissions

Use the same username and password for each demo account. Start at [http://127.0.0.1:8795/login](http://127.0.0.1:8795/login). Select Sign out in the left sidebar before changing accounts.

| Account (username = password) | Key permitted workflow menus | Live observability tabs |
| --- | --- | --- |
| admin | All menus; approval, generation, settings, delivery | All views, job history and rate/budget writes |
| manager | Engineering, Requirement Approval & Execution, Management, Quality & Delivery, Implementation Tracker, Application Showcase | Quality, cost |
| developer | Code Generation, GitHub Autonomy, Engineering Intelligence, Agent Studio, Skill Studio, Failure Studio, Execution Settings & Recovery, Application Showcase, AI Assistant, Non-AI App, Providers | Quality, model/engine performance |
| qa | Quality & Delivery, Implementation Tracker, Application Showcase | Quality, validation phases |
| devops | DevOps & Release Management, Providers, Enterprise Integrations | Quality, performance, health |
| management | Management, Quality & Delivery, Implementation Tracker | Quality, cost |
| release | DevOps & Release Management, Quality & Delivery | Quality, validation phases, health |

Overview and Observability & Cost Intelligence are included for every role. The other role menus are intentionally previews; live non-admin write operations are blocked by the backend, not just hidden buttons.

**For each account:**

1. Sign in and confirm username and role in the sidebar.
2. Check only the assigned menu names are displayed.
3. Open Observability & Cost Intelligence and check only the assigned tabs appear.
4. Refresh the data. No recorded usage/evidence is a valid empty state.
5. As a non-admin, try entering http://127.0.0.1:8795/api/cost-intelligence/summary in the address bar. Expect HTTP 403, not the private admin response.
6. Sign out and revisit the factory URL. Expect the login page. Test an incorrect password and confirm a clear error, then retry.

The manager can view cost evidence, the developer model performance, QA validation evidence, and DevOps/release health; none can view private job detail or edit rate/budget through these restricted APIs. Menu filtering does not extend to the separately authenticated Grafana or the standalone sample; keep them local.

## 6. Try the basic application workflows

Sign in as **admin** to perform the live steps.

**Non-AI: Employee Management**

1. Start the combined factory/.NET launcher (chapter 3B or 4).
2. Open Application Showcase → Employee Management → Open existing application (or Non-AI App → Open application).
3. Add an employee with a synthetic name, for example Demo Employee 01. Refresh the list. Verify the name remains. No real employee data is required.
4. To demonstrate an enhancement, go back to Application Showcase and select Submit enhancement; the common requirement approval page opens. Existing-project code changes need a configured repository and independent acceptance contract.

**AI: HR Policy Assistant**

1. Open AI Assistant. Select `samples/hr-policy.txt` from the project directory, then **Index document**.
2. Choose Offline evidence (no LLM) and lexical retrieval. Ask: “How many annual leave days?”
3. Check the returned policy evidence includes 20 days. The offline path does not call Ollama or incur token charges.
4. Select Ollama with the local service running. Ask again, inspect the grounded answer and later check token usage. Missing model/provider metadata must not be treated as zero consumption.
5. Application Showcase also offers Hybrid application as a proposed new requirement; it is not a deployed hybrid reference app.

**Engineering: four project scenarios**

Go to Engineering, enter a project name and requirement, choose a scenario, select Create plan, review, Approve, then Run approved checks with local workflow. Use a fresh project for each case.

| Scenario | Example | Expected evidence |
| --- | --- | --- |
| Traditional application | Employee create/list | Local database smoke |
| Legacy modernization | Inventory .NET project | Source/project checks, not a migration |
| AI application | HR policy assistant | Ingestion/retrieval evidence |
| Incremental upgrade | TXT/CSV/XLSX policy | Multiple format checks |

Test **Reject** on a separate project and try running its checks; expect execution to be blocked. Use History and Overview → Refresh projects to review progress. A dry_run workflow validates planning without running the live checks.

## 7. Real calculator generation: one end-to-end job

Use **admin**, Docker Desktop, running Ollama with `llama3.2:3b` and the worker image from chapter 4. Choose a local workspace to avoid external repository changes.

Before starting, open Execution Settings & Recovery. Refresh settings; turn on approval, checkpoints and MCP if you want these optional features in the demonstration, then Apply settings. Settings are process-scoped and cannot be changed while a job is active. RTF timeout can be increased within the displayed limits if the local model is slow.

1. Open **Requirement Approval & Execution**.
2. Enter the following Business requirement:

> Create a Python calculator with add, subtract, multiply and divide functions. Handle divide by zero with ValueError. Add discoverable unittest tests for every operation and invalid input. Include README instructions. Use only Python standard libraries.

3. Select **Model** `llama3.2:3b`, **Project mode** `local` (Local workspace), **Engine** `direct`. Enter a descriptive repository identifier if required by the form (no remote repository is created in Local mode).
4. Click **Generate RTF draft**. Wait for the actual model response. RTF means Role, Task, Format. Inspect the structured JSON and Business scope, Repository target, Dependencies, Deliverables and Clarifications.
5. Review the requirement impact/checklist. Resolve clarifications; revise the JSON using Save revision if needed. The checklist is advisory. Click **Approve** when the scope and expected tests are correct.
6. Click **Start approved job**. Copy the resulting 32-character Job ID, RTF draft ID and repository name. The live execution monitor should start automatically.
7. Follow Preflight, RTF, generation, optional MCP analysis, validation, acceptance/checkpoints (when configured), and delivery readiness. Open **Execution timeline**, **Live console**, **Harness evidence**, **Checkpoints**, **Source files**, and **Raw JSON**. The Execution event explorer shows explicit recorded outcomes, latest failure evidence, event counts, phase cards, text/outcome filters, chronological or latest-first order, expandable JSON and copy actions. Use Show problems to inspect failed attempts and warnings, or Jump to latest to follow the newest event. A retry failure remains visible even when the final job passes. Time gaps are relative to the immediately preceding recorded event, not inferred stage durations. Phase cards count recorded completion evidence, not estimated overall completion. The explorer is read-only and does not trigger a retry, GitHub push, or approval.

**Expected result:** `passed` only when the harness test gate passes. Verify source files and discoverable tests; inspect actual test output rather than only a green badge. Acceptance may be not configured, and MCP may be disabled/skipped. Job status may be failed if local dependencies or output quality fail. Do not promise a successful generation on every small-model response.

Stop here for a safe local demo. No GitHub push is required. Keep the job ID to demonstrate observability and role access next.

## 8. Track jobs, recover safely and deliver when approved

**Tracking:** Requirement Approval & Execution → Refresh history. Search by job ID, repository or status. Choose Track job, or paste the job ID and choose Watch job. The timeline updates while the job is running; filter events or click Show MCP events. Pause live watch only pauses UI polling, not the worker. History retains archived records; archived jobs are read-only and cannot be delivered or resumed.

**When a job fails:** Open Harness evidence and identify the first failing item, not just the final Failed status. In preflight, a failed Docker gate means start/fix Docker Desktop first. A model failure needs Ollama/model availability; an engine failure needs log and image inspection. A failed test/acceptance needs source or requirement correction and a fresh approved run. Do not push failed jobs.

**Optional real GitHub delivery (admin only):**

```powershell
gh auth login
gh auth status
git config user.name
git config user.email
$env:DISHARI_GITHUB_OWNER = "YOUR_AUTHORIZED_OWNER"
```

Configure a real Git author if either value is missing (use your own name and email). Set the owner in the terminal that starts the factory, or rerun ConfigureOnly before restart. Restart only after preserving previous job evidence. Perform the new approved job after configuration.

For a passed **active, non-archived** Local job, enter a unique private repository name in the delivery section, select the delivery confirmation checkbox, click **Approve & push to GitHub**, and confirm the real push. New repository names must be unused. Verify status delivered and open the returned GitHub link. Review files and tests before any downstream release.

| Mode | What the harness does |
| --- | --- |
| Local | Generates in a temporary local workspace; optional explicitly approved private-repo publication |
| New | Targets a new private repository, requires gh auth during preflight |
| Existing | Clones configured target/base branch; requires passing original tests and independent acceptance contract; direct engine unavailable |

For Existing use a trusted Python target, Aider/OpenHands/OpenCode as appropriate, and operator-owned `DISHARI_ACCEPTANCE_DIR\<repository>.py` (or built-in calculator-demo percentage contract). Review the resulting `factory/<job-id-prefix>` delivery branch and open a PR manually if desired. No automatic PR or deployment is promised. Never test against important repositories.

## 9. Understand real token usage and quality

Open **Observability & Cost Intelligence** as admin.

| Tab | Check |
| --- | --- |
| Overview | Real retained usage/quality counts and monitoring export status |
| Token cost & budgets | Configure exact provider/model input/output rates and monthly charge threshold |
| Model & engine performance | Recorded durations, attempts and token coverage |
| Infrastructure & integrations | Run checks for local Docker, Ollama, images, Git/GitHub, database/monitoring reachability |
| Usage & job history | Look up the calculator Job ID and examine recorded usage |

**Example:** Input 438 + Output 482 = **920 recorded tokens**. A result of “USD Not priced · 0/3 records priced (partial)” means none of those three records had enough rate/count information for a price. It does not mean zero API consumption.

Ollama's prompt_eval_count and eval_count are recorded from actual response metadata. Direct generation records trusted worker response counts. Unsupported engines contribute measured attempt duration/outcome, not guessed token counts. A failed preflight may record no generation usage. Token records may appear as responses finish, rather than streaming token by token.

To set local Ollama API cost to zero, select Token cost & budgets; Provider=ollama, Exact model=llama3.2:3b, Input USD / 1M=0, Output USD / 1M=0; click **Save future rate**. Use the exact provider/model from the ledger. Rates apply to future records only, not backfill. Unknown counts remain unknown.

Cost (USD) = (input tokens × input rate + output tokens × output rate) / 1,000,000.

Monthly budget is an information threshold over known rate-based token charges. It is not a hard execution limit or provider invoice. Compute, electricity, hardware/storage and provider-specific discounts are not measured. Set cloud rates only from the actual provider/model schedule. Never infer cost savings from missing records.

Quality metrics report retained evidence, not production certification. For the role demo, sign out and view each role's permitted quality, cost, performance, validation or health panels using the same data generated by admin.

## 10. Grafana, logs and traces: live monitoring

Start using chapter 4 (monitoring launch option). The exporter is optional and best effort. It publishes bounded aggregate snapshots about every 15 seconds and metadata logs/traces through Alloy. If export fails, the embedded SQLite ledger can still work.

| Service | Why it exists | Local URL / port |
| --- | --- | --- |
| Grafana | Dashboard and Explorer | http://127.0.0.1:3001 |
| Prometheus | Time-series metrics | http://127.0.0.1:9090 |
| Pushgateway | Receives host metric snapshots | http://127.0.0.1:9091 |
| Loki | Search structured metadata logs | 3100 |
| Tempo | Trace correlation and duration | 3200 |
| Alloy | Receives OTLP and forwards logs/traces | 4318 / UI 12345 |

**Live use case:**

1. Run the calculator job from chapter 7, or use a small real Ollama answer in AI Assistant.
2. In the factory's observability Overview check the last export state. Wait at least one export interval. In Grafana, sign in as admin with the .env password.
3. Dashboards → Software Factory → **Dishari Nova - Measured observability** (display title uses an em dash). Set the time range to cover your run; inspect actual usage, outcomes and timings.
4. Explore → Nova Loki. Query `{service_name="dishari-nova"}`. Inspect metadata events. Prompts, source code, credentials, raw query URLs and full console output are not exported.
5. Explore → Nova Tempo. Use a recorded generation job ID as the trace ID. Look for the exported generation phases. Missing trace evidence may mean no export, stale retention, a drop or no matching trace.
6. If necessary, inspect `docker compose --profile monitoring logs --tail=50` and the factory's export status. Do not treat stale dashboards as health evidence.

Monitoring ports are bound to loopback; Grafana has separate authentication. Services and data retention are local development only (seven-day metrics/logs/traces). Do not expose them. Use the factory's role dashboards rather than sharing the admin Grafana password.

## 11. Advanced studios and integration checks

These menu checks are optional after the first successful job. Use admin for live actions, synthetic requirements, and inspect actual output.

| Menu | Suggested test / expected evidence |
| --- | --- |
| Providers | Refresh enabled providers; Refresh health; Detect technologies. Inspect detected services and frameworks. Allow checks to complete. |
| Engineering Intelligence | Analyze repository; select dependency graph source and Analyze change impact. Inspect inventory and dependencies. This is source analysis, not deployment. |
| Agent Studio | Load offline sample → Create job → Approve → Run planning; expect review_required. Try running a fresh unapproved job; expect 409. This is supervised planning, not unrestricted code execution. |
| Agent Studio / MCP | Enable automatic MCP; Run live MCP validation; inspect initialize/list/inventory/impact steps. Enable before generation if desired. Actual result may be skipped/failed if unavailable. |
| Skill Studio | Load skill catalog → choose skill → View SKILL.md → Plan organizational skills. Refresh history/analytics; selection is advisory, not automatic injection. |
| Failure Studio | Generate & Assign Token; Refresh failure inbox. Inspect a captured failed job. Review a candidate, static validation, approval and diff before any skill publication. Never approve secrets or unsafe source. |
| Execution Settings & Recovery | Refresh / Apply settings when idle; Discover installed models; Run inference probe; Load saved checkpoints using job ID. Checkpoints do not guarantee automatic resume. |
| Quality & Delivery | Refresh metrics; inspect evidence counts and test outcomes. |
| Management / Implementation Tracker | Review architecture slides/roadmap; Refresh tracker. Distinguish implementation from proposed future capabilities. |
| Enterprise Integrations | Refresh capability catalog and review planner. Planned external connectors are not active deployments. |
| Code Generation / GitHub Autonomy | Open the GitHub engineering studio; Check autonomy status. Use Requirement Approval & Execution for the first live run. |

**Optional engines:** Build repository-supplied Dockerfiles only when needed:
```powershell
docker build -t arinova-aider-worker -f Dockerfile.aider .
docker build -t arinova-opencode-worker -f Dockerfile.opencode .
```
These install external packages; validate locally. OpenHands needs a compatible prebuilt image containing SDK/tools; do not label the plain Python image as OpenHands. Auto chooses Direct for local/new and Aider for existing. Fallback is bounded, not guaranteed. Skill learning requires review-mode controls, learning flags and token; no automatic publication.

**Optional advanced RAG:** `requirements-rag.txt`, PostgreSQL/pgvector and a valid DISHARI_RAG_DSN are needed for the advanced API. The base offline AI Assistant does not need PostgreSQL. See the API docs and existing RAG tests; do not claim this optional integration is running simply because Docker is up.

## 12. DevOps and release demonstration

Sign in as **devops** after admin executes the job. Open **DevOps & Release Management**. The UI clearly labels this **SIMULATION ONLY**. It contains the following menus:

| Menu | What is demonstrated |
| --- | --- |
| Pipeline Studio | Sample build and CI evidence |
| Environment Management | DEV → QA → UAT → Staging → Production |
| Artifact Registry | Sample versioned artifact |
| Release Approval | Human approval gates |
| Deployment Monitor | Promotion status |
| Rollback & Recovery | Previous stable artifact |
| Infrastructure Studio | Sample infrastructure choices |
| Security & Compliance | Sample scans and quality gates |
| Configuration Studio | Configuration/secret-reference concepts |
| Cost & Metrics | Sample delivery metrics |
| Failure & Learning | Simulated learning from deployment failure |

1. Select Environment Management. Verify sample DEV/QA stages passed and UAT awaits approval.
2. Select Release Approval and click Simulate approval & promotion. Watch stage progression and sample evidence; no external pipeline runs.
3. Click Simulate failure and verify the selected stage fails. Click Simulate rollback to reset the artifact to the earlier simulated version.
4. Click Reset demo. Sign out and sign in as release. Repeat the release approval/promotion preview, then open live Observability & Cost Intelligence → Infrastructure & integrations to run genuine local health checks.
5. As QA log in and view Validation phases; as manager and management review measured costs; as developer inspect model/engine performance.

The boundary is intentional: release workflow evidence is simulated; observability health probes and recorded job metrics are real when their local dependencies are available. No Kubernetes, Azure DevOps, Jira or production deployment is triggered by these controls.

## 13. Optional GitHub issue intake

Only run this after the local and manual GitHub delivery scenarios pass. Use a trusted private synthetic inbox and dedicated disposable target. Configure the issue labels and targets before enabling polling; the feature may automatically start work when a trusted label is present.

```powershell
$env:DISHARI_GITHUB_OWNER = "YOUR_AUTHORIZED_OWNER"
$env:DISHARI_ISSUE_REPO = "engineering-inbox"
$env:DISHARI_ISSUE_TARGETS = @'
{"new":{"mode":"new","repository":"new-python-demo","stack":"python"}}
'@
$env:DISHARI_GITHUB_AUTO = "1"
```

The example inbox and targets must be created/configured deliberately, and the target name must not already exist for a new repository. Make sure `gh auth status`, worker images and Ollama are ready. If approval enforcement is enabled, unattended issue submission can be blocked because it lacks an approved requirement ID; use Requirement Approval & Execution manually for a supervised run. Never disable governance just to force a demo. Stop the previous app before restarting in the configured terminal. Follow `docs/GITHUB_AUTONOMY_POC.md` for detailed pilot limits.

1. In your private inbox, create labels **dishari-ready** and **dishari-target:new**. Create one issue for the calculator with clear acceptance criteria.
2. Only when you intend the worker to pick it up, apply the two labels. The listener polls every 60 seconds and submits one job at a time; the approval/RTF configuration may block work pending review.
3. Open GitHub Autonomy → Open GitHub Autonomy Studio (admin). Check status and track the job in the queue. Inspect all job/test evidence.
4. Approve actual delivery only when appropriate and inspect GitHub afterward. No real production integration or automatic deployment is included.
5. Stop polling when done: remove DISHARI_GITHUB_AUTO and restart after active jobs finish.

Do not operate on customer repositories, enable polling casually, expose GH CLI credentials or assume live GitHub connectivity from a simulated menu. The issue intake pilot is Python-only, single-process, with a local deduplication ledger; blocked/interrupted records require manual review.

## 14. Troubleshooting, validation and shutdown

| Symptom | Action |
| --- | --- |
| start-monitoring.ps1 not recognised | Check current directory, branch and commit. Test-Path .\start-monitoring.ps1 should be True. Use the existing worktree. |
| Port 8795 already occupied | Get-NetTCPConnection -LocalPort 8795 -State Listen; inspect OwningProcess. Stop only your own known idle service or use -Port 8796 and corresponding URL. |
| Login missing / API 403 | Start explicitly with DISHARI_DEMO_LOGIN=1 and DISHARI_REVIEW_MODE=1. Use 127.0.0.1 or localhost consistently. Sign in as admin for live operations. |
| Docker preflight failed | Start Docker Desktop and wait for docker version --format '{{.Server.Version}}'. Inspect worker image; do not skip the gate. |
| Ollama / RTF timeout | Check ollama list, /api/tags, exact installed model, Docker-to-host connectivity. Increase timeout within limits; retry a fresh draft. |
| Employee not ready | Use the combined .NET launcher, verify http://localhost:5080 and logs/employee.err.log. Allow health refresh to complete. |
| No cost or trace | Generate real measured usage, confirm export state, exact model rates and dashboard time range. Old prices are not backfilled. |
| Archived / failed job | Inspect history and evidence. Preserve files; use fresh approved job instead of trying to deliver or resume archived work. |

**Regression checks** in a separate terminal at the project directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
dotnet build examples/employee/Employee.csproj
docker compose --profile monitoring config --quiet
docker compose --profile monitoring ps
```

For the app's scripted checks use ` .\validate.ps1 -SkipBrowser` (requires .NET 10 and test dependencies). CI includes Linux pytest, .NET build, monitoring ingestion, and role/login browser smoke tests. At application baseline 08b252a these CI jobs passed; the separate Windows E2E startup/employee health browser check failed waiting for the health response (showing Running). Full Windows acceptance remains open. See [CI run 49737788965](https://github.com/rvnextgendev/arinova-ai-engineer-lab/actions/runs/49737788965) and recheck each newer commit. Live local Ollama and actual GitHub delivery depend on your services and credentials.

**Stop and keep history:** Wait for jobs to finish; Ctrl+C in the launcher. Stop monitoring without deleting named volumes:
```powershell
docker compose --profile monitoring stop grafana prometheus `
  pushgateway loki tempo alloy
```
Keep `demo-auth.db`, `requirement-approvals.db`, review events, studio/learning databases, `%USERPROFILE%\.dishari-nova\cost.db`, and the configured workspace/history path (default `%TEMP%\dishari-codegen`). Back up securely while idle; temporary workspaces can be cleaned by Windows. Never use down -v, prune, or delete data as a routine restart.

## 15. Acceptance checklist for the presenter

Record actual job IDs, statuses and evidence. Do not mark untested or simulated actions as live passes.

| Check | Expected outcome / evidence |
| --- | --- |
| Branch / startup | integration/nova-v07, correct commit, login page visible |
| Login and logout | Valid login, invalid password message, logout returns to login |
| All seven roles | Correct menus; non-admin direct admin API returns 403 |
| Non-AI sample | Synthetic employee created/listed; separate .NET service healthy |
| Offline AI | HR policy answer with 20 days evidence |
| Engineering gate | Approved checks run; rejected project blocked |
| Live calculator | RTF, approval ID, job ID, files, real tests and status captured |
| MCP (if enabled) | Actual step status; record disabled/skipped/failed accurately |
| Job history | Search by previous ID; history and evidence available |
| Measured usage | Token coverage, known cost and unknown records clearly shown |
| Monitoring (if enabled) | Export fresh, Grafana metrics, actual logs and trace evidence |
| Role observability | Manager cost, developer performance, QA validation, DevOps health |
| Release simulation | Promotion, induced failure and rollback marked simulation |
| Optional GitHub push | Passed active job, explicit approval, delivered repo/branch verified |
| Shutdown | No unintended service changes; history preserved |

**Suggested presentation order (15 minutes):** 2 min login/setup and role matrix; 3 min application showcase and offline AI; 4 min prepared calculator approval/job history (real generation time varies); 3 min measured usage/Grafana and manager/developer/QA role switches; 3 min DevOps release simulation, limitations and future scope. Pre-run a real local job so a slow model does not stall the talk.

**Further reading in this repository:** OBSERVABILITY-RUNBOOK.md (monitoring, cost, permission scopes); docs/GITHUB_AUTONOMY_POC.md (issue listener); docs/V041_TEST_GUIDE.md (optional engines); docs/HARNESS_DEMO.md (harness evidence); and the main [GitHub branch](https://github.com/rvnextgendev/arinova-ai-engineer-lab/tree/integration/nova-v07). Older sprint guides are historical and may reference older branches or SDKs. This guide takes precedence for the unified local demo setup.

**Next steps, not implemented promises:** production identity integration and per-project authorization, independent live PM/QA/DevOps approvals, CI/CD deployment integrations, complete engine token metering and billing reconciliation, real cloud infrastructure and production security hardening.


## Model Routing Policy Studio (optional)

Sign in as admin and open **Model Routing Policies** in the Build & intelligence or Development navigation group. Existing models, code generation and approval behavior remain unchanged until you enable the policy and request model `auto`.

1. Start Ollama. Click **Discover installed models**. For a switching demo, install both `llama3.2:3b` and `qwen2.5-coder:7b` if your hardware supports them.
2. Edit the ordered rules. For Code generation, enter keywords such as `calculator, create, implement` and ordered local models `llama3.2:3b, qwen2.5-coder:7b`. The order determines preference; score and tier are configured descriptive categories, not measured model capability. Set max switches to 1 and enable generation and/or validation failure.
3. Use **Preview routing** with “Create a Python calculator”. The installed model list comes from Ollama; the failure paths in this preview are simulations, not real inference or historical jobs.
4. Enable adaptive routing, then **Save and activate policy** and confirm. Policy changes are versioned in the local `model-routing.db` (override with `DISHARI_ROUTING_DB`). Load an older revision and save it as a new revision to roll back.
5. In Requirement Approval & Execution, enter `auto` as the model and generate a draft. Inspect the initial model and eligible fallback candidates in the impact review. Resolve clarifications, approve, and start. The immutable routing snapshot follows the approved draft; edits to global policy do not change that draft.
6. Review the live execution timeline and Model Routing Policies → Actual job routing evidence. A generation or validation failure can trigger a switch to the next installed, authorized model within the existing attempt budget. A successful first model never switches artificially. Select a recorded job or refresh its history to inspect the current/initial model, switch reasons and policy version. Active job evidence refreshes while visible.
7. An unavailable initial model, failed infrastructure preflight, disabled policy, explicit model, exhausted budget or unavailable fallback does not authorize arbitrary retries. RTF normalization itself is not retried by this generation policy. Existing acceptance, protected test, Docker isolation and delivery gates still apply. The only supported provider in this implementation is local Ollama; existing provider usage and cost recording still applies per actual model call.


## Direct engine completeness and timeout troubleshooting

The Direct worker streams provider output, reports progress without publishing partial source, and validates the complete file bundle before writing it. Provider completion reason `length` triggers one bounded retry with a larger output budget. The worker records explicit status for context-budget refusal, truncated/incomplete stream, invalid JSON/syntax, missing source/tests/README, HTTP/memory failures and timeout. The original compilation, unittest and independent acceptance gates remain mandatory where configured.

Under **Execution Settings & Recovery**, select Compact (8K context / 3K output / 4K retry), Balanced (16K / 4K / 6K, default), or Extended (32K / 6K / 12K). Increased context consumes additional Ollama memory; use Compact if memory is limited and split large requirements into independently validated tasks. The worker estimates the prompt budget conservatively, preserves the approved requirement and includes full files only when they fit; it will reject edits to files not included. Profile selection is process-scoped; set `DISHARI_DIRECT_PROFILE=compact|balanced|extended` before startup for a persistent launcher choice. In Requirement Approval & Execution choose an attempt timeout (up to 900 seconds) and bounded maximum engine attempts (up to 8). A timeout is per generation attempt, including up to two Direct provider requests; switching uses the existing shared attempt budget.

For an independent calculator acceptance demo use **repository `calculator-four-ops-demo`**, local mode, Direct engine, and requirement: “Create calculator.py with add, subtract, multiply and divide functions; support integers and decimals; divide by zero raises ValueError; reject strings, None and booleans with TypeError. Include test_calculator.py and README.md. Acceptance contract: calculator-four-ops.” A trusted acceptance script checks all four functions; a model that generates only one operation cannot pass even if its own tests pass. This is an explicit named contract, not a general-purpose verifier.

Restart only when Docker/Ollama is unhealthy or after pulling updated code. Check `docker version`, `ollama list`, `ollama ps`, and the job's preflight, direct attempt and console evidence. Do not delete data volumes or history as part of troubleshooting. For slower hardware test a small requirement first with a longer timeout; if memory is insufficient, select Compact or a smaller tested model before escalating.


## Human Control Center — legacy opt-in review pilot

For the newer guided/governed workflow, follow the [local verification guide](docs/LOCAL-VERIFICATION.md) and Governed lifecycle section below. This legacy section describes the previous review policy.

Requires the existing localhost role login and review mode. Open **Human Control Center** from any of the seven accounts. Admin creates a review or selects an existing completed, undelivered **local/new Python** job with a consumed approved requirement and retained workspace. Enrolling that job blocks its original GitHub delivery. Existing jobs not enrolled and drafts without bound tasks keep the previous behavior.

1. Admin creates a requirement, architecture or budget task and may bind it to an exact unconsumed requirement draft ID. Manager records a decision. Bound gates block generation until the current exact config/spec has been approved; a changed draft requires a fresh bound decision. Existing admin RTF approval is still required. Other operational tasks record a decision and audit only, not actual budget changes, incident recovery or cloud deployment.
2. Admin enrolls a finished job by its job ID. Sign in as **developer / developer**. Open My open tasks, select the review, edit files in the built-in plain-text editor or download ZIP and edit in VS Code. Import root files or an edited extracted folder; save a new immutable revision with rationale. Original source and all saved revisions persist in SQLite. Use Compare revision to inspect original versus saved source. Do not edit the original job workspace.
3. Developer submits the saved revision for Docker validation. Uses the existing isolated network-disabled Python compilation/unit-test worker and the original independent acceptance contract when configured, plus credential-pattern heuristics and source-integrity checks. A failed validation returns to developer; automated results, not UI demo flags, decide QA readiness.
4. Sign in separately as **qa**, then **admin** (security reviewer), **devops** (delivery readiness, not actual environment deployment), and **release**. Each assigned reviewer records their own rationale; return sends it back to development and invalidates validation. No admin skip of developer, QA, DevOps or release gates. This is local demo RBAC, not production SSO or tenant isolation.
5. After release approval, admin opens the approved validation job via Human Control Center and uses the existing Requirement Approval Studio GitHub delivery action. Only the exact approved revision digest can be delivered. Source edits after validation are rejected. An archived job cannot be pushed: admin can reopen an approved archived revision to require fresh validation and approvals. Interrupted validation may be returned to developer by admin. No automatic GitHub push, pull request, production deployment, or automatic learning publication occurs.
6. An approved changed revision can propose a mapped learning candidate as admin when the existing Learning Studio pilot is enabled; use that studio for static validation and separate approval. Deadline status and admin escalation are local audit records, not email or pager notifications.

Review database: default `human-review.db` inside the configured codegen directory; override `DISHARI_HUMAN_REVIEW_DB`. For durable history set this and the job workspace/history directories to persistent storage and back them up while idle. Do not delete the registry while delivery evidence is retained. Gate policy deliberately fixes developer → validation → QA → security → DevOps → release, with configurable per-case SLA and optional bound intake tasks. This pilot does not support editing existing-repository projects, binary files, a bundled Monaco editor, or production multi-tenant authorization. The security check is heuristic, not a comprehensive security scan.

## Governed lifecycle — PM to release readiness (no DevOps execution)

The Human Control Center now has two policies. **Existing review (legacy)** keeps the original developer → isolated validation → QA → admin/security → DevOps → release process and its separately confirmed Git delivery. **Governed lifecycle** adds mandatory project-manager intake, independent engineering, dedicated security reviewer, QA, product-owner acceptance and a release manager. It is opt-in and ends at release readiness. The default remains local/new Python without external publication. The optional governed PR policy supports bounded existing Python repositories and README-only scaffold targets. It creates a feature branch and draft PR before engineering/QA; it never merges, deploys, or changes the base branch.

1. Start in localhost role-login and review mode (`DISHARI_DEMO_LOGIN=1`, `DISHARI_REVIEW_MODE=1`). In Requirement Approval & Execution, as admin, generate a fresh RTF draft for a **local/new Python** requirement (or Existing Python project for governed PR). Leave it unconsumed. Copy its draft ID. Existing RTF approval still applies.
2. In Human Control Center → Create a human review, select **Requirement clarification**, **Governed lifecycle — PM to release**, enter the draft ID, title, rationale and one concrete acceptance scenario per line. The exact draft configuration, specification and scenarios are captured. For optional GitHub publication, tick the PR policy here before the PM approves. See setup below. The `manager` account sees the assigned task, checks the scenarios and records its approval rationale. If the draft changes, create and approve a new governed task before execution.
3. Admin performs the existing RTF approval and starts generation. Generation cannot consume a bound draft without the exact manager decision. Governed intake also disables the legacy direct delivery endpoint, even before code enrollment.
4. After generation finishes, admin enrolls its job ID as **Governed lifecycle** in Human Control Center. A governed intake automatically enforces this policy even if the enrollment form selects legacy. Previously completed jobs without governed intake are still eligible for the existing legacy workflow only.
5. Sign in separately as `developer`. Review source, compare immutable revisions, edit in the existing text editor or export/import through VS Code, save with rationale, then submit the exact saved revision for Docker validation. The original generated workspace is not modified. Automated worker checks are Python compilation, discoverable unit tests, configured independent acceptance, credential heuristics and source integrity. If the governed PR policy is enabled, passing validation automatically publishes the exact saved revision as a draft PR; engineering remains blocked until the publisher succeeds.
6. Review each subsequent assignment as the real signed-in account. The server enforces stage ownership, current revision, version, checklist and nonempty review evidence:
   - `engineering`: architecture, interfaces, maintainability and automated test evidence.
   - `qa`: inspect automated results and record independently executed regression/negative scenarios. No non-production environment is provisioned here.
   - `security_reviewer`: inspect credential-pattern results, dependencies and permissions; manually document findings/limitations. This is not a comprehensive scanner.
   - `product_owner`: confirm every business acceptance scenario captured at PM intake; product owner cannot edit or export source.
   - `release`: inspect the exact role decisions, acceptance evidence and release risk. No DevOps stage is required in this policy.
7. A return sends work back to the developer and invalidates current approval evidence. Fresh validation and all subsequent approvals are required, even without a source edit. The audit trail retains previous decisions and checklist evidence. Stale version submissions and cross-role approvals are rejected.
8. The visual milestone bar, role ledger, checklist, source comparison and audit trail are driven by the stored server state. Click any milestone for recorded evidence. Release-ready cases expose a JSON evidence manifest containing the PM snapshot, revision digest, validation result, role attestations and audit. Admin/developer can export the immutable reviewed source ZIP. Release-ready is **not** deployed and does not unlock legacy Git delivery.

Role demo credentials use the existing localhost convention (username equals password); the three additional accounts are `engineering`, `security_reviewer`, and `product_owner`. These are not enterprise identities, SSO, or production RBAC. Existing accounts and legacy reviews remain unchanged. Reviewer checklists are **human attestations**, not fabricated scanner, UAT or regression results.

Regression: `python -m pytest tests/test_human_review.py tests/test_governed_git.py tests/test_demo_auth.py -q`. Browser smoke (disposable isolated application; Docker results explicitly stubbed): install Playwright/Chromium and run `python e2e/governed_lifecycle_check.py`. Set `DISHARI_E2E_PR=1` to exercise the PR failure/retry and approval screens using the in-memory GitHub fixture. Neither test publishes to GitHub or deploys anything.

### Optional automatic feature branch and draft PR

Use a dedicated **private test repository** under your authorized GitHub owner. For a local/new scaffold, initialize the repo with only a README and its intended base branch first. For changes to an existing bounded Python project, use Existing mode with a compatible existing-project generation engine (not Direct). Repositories with unsupported visible files, changed original tests, tracked source deletions, symlinks, or submodules are deliberately rejected. The optional publisher does not initialize repositories, force push, update protected base refs, or modify hidden workflow/config files.

From PowerShell, set the non-secret configuration and authenticate the GitHub CLI (use the appropriate approved identity; do not paste tokens into requirements or logs):

```powershell
gh auth status
# If needed: gh auth login
$env:DISHARI_GITHUB_OWNER = "rvnextgendev"
$env:DISHARI_GOVERNED_PR = "1"
$env:DISHARI_GOVERNED_PR_REPOS = "rvnextgendev/calculator-demo"
.\start.ps1 -SkipInstall
```

The allowlist is comma-separated **owner/repository** names. Replace the example with the actual test repo. The GitHub identity needs access to private repository contents (read/write) and pull requests (read/write); organization policies and draft PR availability must permit it. Branch/PR events can trigger existing repository CI workflows. Confirm the selected non-production test repo has no automatic production deployment triggered by feature refs or draft pull requests.

1. In Requirement Approval & Execution, choose Local or New for a README-only initialized target, or Existing for an actual Python repository. Enter the target repository name only and base branch (e.g. `main` or `develop`), then generate the RTF draft.
2. As admin, create a governed requirement task with the draft ID and acceptance scenarios; check **Automatically create a feature branch and draft PR after developer validation**. This reads and pins the private target and exact base commit before PM approval; it does not create a branch or write GitHub at this point.
3. Manager verifies target, base commit and acceptance scenarios, approves, then admin performs the existing RTF approval and generation. Enroll the generated job in Human Control Center as before.
4. Developer reviews and approves the saved revision by submitting it for validation. Only after all configured automated checks pass does the publication worker create the Git tree and commit, then create `factory/<review-id>-r<revision>` and open a **draft** PR targeting the approved base. The branch is created from the exact pinned base commit. Existing base files are preserved except supported reviewed changes. New/local mode preserves the README unless the approved output includes a replacement. GitHub credentials are used only by the host CLI, not the AI workspace.
5. Review GitHub delivery cards (repository, base SHA, feature branch, commit SHA, draft PR number/link, status). Engineering and QA cannot advance on a failure. Developer can use **Retry feature branch & draft PR** after fixing connectivity or permissions; a retry reconciles the exact branch/PR instead of creating a duplicate. An admin may recover an interrupted publication after restart. A changed or conflicting branch, closed PR, or advanced base blocks review rather than overwriting, merging, or rebasing; create a fresh approved intake if the base advanced.
6. Engineering, QA, security, product owner, and release manager attest against the exact published revision. Before each approval the backend checks that the PR remains an open draft, for the pinned base and feature commit. QA also records its branch-related regression evidence. This does not run repository CI or deploy a test environment itself; existing remote workflows may run independently.
7. Returning a revision invalidates local approvals. Editing creates a new immutable revision and, after fresh validation, a new feature branch/draft PR. Retrying the same revision reuses its matching draft PR. Previous PRs remain draft and are marked superseded in the local audit; the app does not close/delete remote refs or PRs automatically. Release-ready records are evidence for manual handoff, not live GitHub approvals, merge permissions or deployment commands. GitHub branch protection and permissions must be configured separately; users with external privileges may still change a PR outside Nova.

Disable new live publication by unchecking the policy when creating intake or setting `DISHARI_GOVERNED_PR=0`. Existing policy-off governed and legacy reviews continue to work as before. An enrolled PR-policy case never falls back to legacy direct Git delivery.

## Guided workspace — quick start for first-time users

The same studios, APIs and role permissions remain available. The default navigation for a new account is **My Workspace**; switch to **Mission Control** for live job monitoring or **All Studios** for the full authorized menu. Existing saved navigation preferences are retained. Search with a task name such as "approvals", "regression", "tokens", or "pull request"; use the star to pin a frequently used studio. Change Appearance in the sidebar to light, dark, or system.

### Administrator / requirement setup

1. From Overview choose **Start a requirement**. Describe the business goal in plain English, then select the project type and repository/base when applicable. Model, engine and retry settings are under **Advanced**.
2. Generate the requirement draft. Edit engineering role, task, deliverables and open questions as ordinary form fields; the editable RTF JSON remains available under Advanced. Save changes and resolve clarifications before approving the structured draft.
3. Choose **Assign requirement review** from the project manager handoff card. It opens Human Control Center in another tab with the exact saved draft ID and governed review type already filled. No task is automatically created: confirm the title, acceptance scenarios, context and optional GitHub publication policy, then assign to the project manager.
4. After the manager records approval, return to the requirement tab and refresh linked reviews. Start the structured, approved job only when the applicable gates are complete. The backend verifies the exact approved specification and configuration; a changed draft requires renewed approval.
5. In the job monitor, a passing live job exposes **Assign developer review** with the job ID prefilled (or **Open existing review** when already enrolled). The legacy path remains available for jobs without a governed intake. Archived jobs are read-only. The existing job history, evidence explorer and explicit legacy delivery controls are retained.

### Assigned reviewers

- Use Overview → **Open my reviews** or Human Control Center → **Open next assigned review**. The queue can be searched by title, reference ID, role or status; the count cards also filter the queue.
- The case's next-action card tells you what to do. For developers, open the source editor, find files by name, optionally export/import an isolated revision with your IDE, and save or discard edits before submitting. For engineering, QA, security, product owner and release manager, inspect the applicable evidence, complete the displayed checklist, add specific findings, then approve or return for changes. Checkboxes are human attestations, not automatic test results.
- Search and navigation do not change permissions. Only the assigned role can make its decision. Review notes are not automatically submitted, and draft/job shortcuts do not create a review until the administrator confirms it.
- The existing audit, comparison, evidence and optional GitHub draft PR panels remain available. Release readiness is a manual handoff, not a merge or deployment. The current local role login is a pilot authorization model, not production tenant RBAC.
