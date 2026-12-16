# Dishari Nova integrated local lab
From repository root: cd dishari-nova-integrated; powershell -ExecutionPolicy Bypass -File .\setup.ps1
Requires Python 3.11. Open http://localhost:8795. FastAPI serves the sibling dishari-nova-ui dashboard directly. No archive or copying required.
The unified launcher starts the Employee application using .NET 10.
For AI: ollama pull llama3.2; ensure Ollama is running. Offline extractive mode requires no model.
Upload samples/hr-policy.txt and ask about annual leave. Create a project, approve and run checks.
Tests: .\.venv\Scripts\python.exe -m pytest -v
Optional Docker: copy .env.example to .env, replace passwords, then docker compose --profile data up -d postgres or docker compose --profile monitoring up -d grafana. Grafana port 3001. These services are not wired to the app.
Local lab only: no production auth, semantic embeddings, real code generation, legacy migration or deployment. Backstage, Kestra, OpenHands, LangGraph, MCP, Deep Agents, Keycloak and OPA pending. Use synthetic data only.

## Management presentations
Open Management in the dashboard or http://localhost:8795/presentation. The original briefing is at /presentation/original. Both HTML files are also available offline under docs/. Future sprints are proposals, not completed capabilities. Run validate.ps1 -SkipBrowser for regression and validate.ps1 with running services for browser checks. SQLite security remediation and full Windows acceptance remain pending.

## V0.8 Observability & Cost Intelligence

See [the observability runbook](OBSERVABILITY-RUNBOOK.md) for the optional monitoring
stack, startup commands, measured provider usage, rate-based job costing, budget
alerts and validation. Existing flows and review gates remain unchanged.

The unified launchers now enable local SQLite demo login by default. Sign in as admin/admin for the complete existing workflows, or use the manager, management, developer, qa, devops and release accounts (username equals password) for assigned menus and scoped read-only observability. These are localhost demo credentials, not production auth. See the runbook for the permission matrix.
