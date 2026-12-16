# V0.8 — Observability & Cost Intelligence

Additive upgrade to the existing local Software Factory. Approval, fallback, evaluation, security/learning rules and manual Git delivery remain unchanged. The original live /observability event stream remains available.

## Run on Windows

From the repository root, pull the existing branch and start Docker Desktop:

    git switch integration/nova-v07
    git pull --ff-only
    cd dishari-nova-integrated
    # First time only: copy .env.example to .env; edit both passwords.
    if (!(Test-Path .env)) { Copy-Item .env.example .env }
    notepad .env
    if (!(Test-Path .venv\Scripts\python.exe)) { py -3.11 -m venv .venv }
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    ollama list
    # Optional: ollama pull llama3.2:3b
    # Stop the previous factory only after active jobs finish.
    .\start-monitoring.ps1 -StartFactory

Open http://127.0.0.1:8795 and select **Observability & Cost Intelligence**. The unified launchers now enable local role login by default. Sign in as admin for the full studio. Open Requirement Approval Studio, generate RTF, approve and execute, then open job history to inspect its actual ledger. Workers and GitHub settings are unchanged. For the .NET Employee Management sample, use the existing setup launcher instead of running another factory instance. It also enables demo login by default.

Grafana: http://127.0.0.1:3001 (username admin, password from GRAFANA_PASSWORD in .env). Navigate to Dashboards → Software Factory → Dishari Nova — Measured observability. Grafana Explore provides Nova Loki (metadata logs, query {service_name="dishari-nova"}) and Nova Tempo (trace ID lookup; a codegen job ID is its trace ID). Pushgateway receives aggregate snapshots every 15 seconds. Check export freshness and last push state; stale data is not proof the factory is healthy. Prometheus UI: http://127.0.0.1:9090.

### Present the monitoring architecture

From **Observability & Cost Intelligence → Telemetry Architecture**, open the separate educational view (available to all seven signed-in demo roles). It preserves the existing dashboard and selected tab. Click the application, exporter, each service, or signal filters to see its responsibility; use Play example, Next step and Reset for a successful or failed calculator walkthrough. Example LogQL, Tempo trace lookup and PromQL explain how to investigate a job in Grafana. The replay is explicitly illustrative, makes no telemetry requests, does not run an AI job, and grants no additional data permissions. Admins can continue to use the existing Open Grafana link for live dashboards and Explore.

Without Docker monitoring the embedded studio and ledger still work:

    $env:DISHARI_REVIEW_MODE = '1'
    Remove-Item Env:DISHARI_MONITORING -ErrorAction SilentlyContinue
    .\start.ps1 -SkipInstall

Stop only monitoring containers (preserves named volumes and local history):

    docker compose --profile monitoring stop grafana prometheus pushgateway loki tempo alloy

Do not run down -v, prune volumes or delete SQLite files to restart; historical usage and pricing could be lost.

## Local role login

Use the same username and password for each **localhost demo account**:

| Account | Assigned workflow menus (in addition to Overview) | Live observability |
| --- | --- | --- |
| admin | All existing menus and live operations | All, including job history and rate/budget edits |
| manager | Engineering, Requirement Approval, Management, Quality & Delivery, Implementation Tracker, Application Showcase | Quality, cost and monthly budget |
| management | Management, Quality & Delivery, Implementation Tracker | Quality, cost and monthly budget |
| developer | Code Generation, GitHub Autonomy, Engineering Intelligence, Agent Studio, Skill Studio, Failure Studio, Execution Settings & Recovery, Application Showcase, AI Assistant, Non-AI App, Providers | Quality, models, engine attempts and phases |
| qa | Quality & Delivery, Implementation Tracker, Application Showcase | Quality and validation phases |
| devops | DevOps & Release Management, Providers, Enterprise Integrations | Quality, performance and infrastructure health |
| release | DevOps & Release Management, Quality & Delivery | Quality, validation and infrastructure health |

All roles receive Observability & Cost Intelligence with assigned tabs only. Non-admin legacy workflow menus are previews (DevOps/release simulations are interactive); live approval, generation, deployment and configuration operations remain admin-only. Observability uses retained shared local aggregates, not per-project/tenant records, and missing records are not fabricated. Grafana has its own login, not the factory authorization model.

The demo accounts and hashed passwords/session tokens are stored in SQLite (default `demo-auth.db`, override `DISHARI_DEMO_AUTH_DB`). Generic credentials are **not production authentication**. Keep the factory bound to localhost. To explicitly enable login if an old terminal exported the legacy flag:

    $env:DISHARI_DEMO_LOGIN = '1'
    $env:DISHARI_REVIEW_MODE = '1'
    .\start-monitoring.ps1 -StartFactory

For an isolated, explicitly unlocked legacy automation sandbox only, `DISHARI_DEMO_LOGIN=0` retains the historic behavior. Sign out and sign in as another role to test the permitted menus. Never expose either mode publicly.

## Measurement and cost

- Default ledger: %USERPROFILE%\.dishari-nova\cost.db (override DISHARI_COST_DB). Independent of approval/job history databases; back it up with them. DISHARI_COST_TRACKING=0 disables new writes; existing data stays readable.
- Actual provider-reported Ollama input/output counters are recorded for RTF normalization (including retries), host answers and agent plans using the built-in Ollama adapter, advanced RAG embeddings and judges, model probes and trusted Direct Docker worker requests. Embedding reports no generated output; missing input counts stay missing.
- Direct worker emits structured counters with a host-created per-container marker, without parsing generated source. Aider/OpenHands/OpenCode attempts record measured duration and outcome but **not** hidden provider call counts or token counts. Those entries are explicitly unpriced. Timed-out or incomplete provider calls may still have consumed tokens; absent counters remain null. Usage record count includes opaque engine attempts; it is not a provider invoice or total call count.
- Configure exact provider/model rates in the UI (USD per million input and output tokens). Both counts and both rates are required to compute a charge. For a model confirmed to be entirely local, set both rates to zero to represent its no-per-token API fee. Electricity, hardware, storage, cached/discounted token categories and provider invoices are not measured. Nothing is priced automatically without user-provided rates.
- Charge = (input tokens × input rate + output tokens × output rate) / 1,000,000. Rates are versioned and stored on each ledger row. Rate edits affect future operations only. No fabricated backfill for old jobs. Partial totals show coverage and unpriced records.
- Draft inference is linked to the approval ID, then included in job-cost lookup. Retries count separately. A job that failed preflight before inference may have no usage records (or draft usage if already normalized). Existing historical jobs remain searchable.
- Budget alert is a configured monthly USD threshold over known rate-based charges in UTC; incomplete data cannot establish that spending is below budget. It is informational, not an autonomous execution block.

## Observability, coverage and security

- Existing quality/test evidence and bounded request / phase / engine attempt records feed the embedded UI and Prometheus. No prompts, documents, code, credentials, console output or raw query URLs are exported. Metrics use bounded outcome/category labels rather than job IDs; metadata logs and traces correlate by generated IDs.
- Infrastructure checks are live local HTTP/CLI probes (Docker daemon, worker images, Ollama models, Git/GitHub authentication, database port, Employee sample, monitoring services); an enabled/configured flag is not proven connectivity. DevOps and Jira/Azure DevOps planned simulations remain simulation-only.
- New routes require the existing localhost review gate. With demo login enabled, admin retains full access; non-admin sessions have explicit read-only role-summary and role-health scopes. The old all-data endpoints, job lookups and writes remain admin-only. Pricing and budget mutation require a same-origin request with a Studio header. No login bypass for scraping: host initiates localhost push; application never binds to a public interface.
- All monitoring ports bind to loopback. Grafana uses password login; Loki, Tempo, Pushgateway and Alloy are trusted **local development** services, not hardened multi-tenant or Internet-facing endpoints. Do not expose these ports. No Docker socket mount. Logs/traces retain seven days; Prometheus retention is seven days; local ledger persists until operator maintenance.
- Export is optional and best effort. A bounded queue drops metadata when unavailable, exposes the drop count and errors, and never interrupts code generation. This is not a billing reconciliation or production security certification.
- Future providers should invoke factory.cost_intelligence.record or record_openai_compatible once per actual operation, using trusted usage counters. No cloud provider is enabled by adding the adapter. Add engine-specific trusted usage adapters later; never guess counts from words or characters.

## Validation

    .\.venv\Scripts\python.exe -m pytest -q
    docker compose --profile monitoring config --quiet
    docker compose --profile monitoring ps

On a separate disposable local review instance with empty cost/events DBs, e2e/observability_check.py exercises menu navigation, pricing, budget, health and Requirement Approval Studio. Set DISHARI_E2E_DISPOSABLE=1 only for test databases; this enables rate/budget write tests. The script uses Playwright; set DISHARI_E2E_URL for another port. No real provider inference, GitHub push or deployment is performed by this test.

For a true end-to-end run: start Ollama and the existing worker images, generate a new calculator requirement with the Direct engine, approve it, run generation and verify job ID, provider counters, price coverage, test result and Grafana export. Live Docker/Ollama requires the local services; unit tests use explicit mocked provider response fixtures and temporary databases.

The CI role browser smoke (`e2e/role_login_check.py`) checks all seven demo logins, menu visibility, scoped live dashboard, denied direct admin API calls and logout on isolated databases.
