# Sprint 1 — unified startup

From the repository root, enter dishari-nova-integrated and run:

    powershell -ExecutionPolicy Bypass -File .\setup.ps1

Prerequisites: Windows PowerShell, Python 3.11 (py launcher), .NET 10 SDK, package restore access. Stop existing listeners on 8795 and 5080 before starting. The script never kills unrelated listeners.

The script builds Employee Management, starts both services, checks their HTTP endpoints, opens the dashboard and monitors child processes. Use -NoBrowser to skip opening the dashboard. Ctrl+C requests shutdown; verify both listeners are gone afterward.

- Factory: http://localhost:8795
- Employee: http://localhost:5080
- Logs: logs/factory.out.log, factory.err.log, employee.out.log, employee.err.log
- Ollama and Docker services remain optional and are not started.
- Employee SQLite data is relative to the process working directory (examples/employee/bin/Debug/net10.0); previous manually launched databases are not migrated.

## Acceptance checks (not yet executed on Windows)
1. Start both services with one command.
2. GET /api/providers on 8795 and /api/employees on 5080; expect HTTP 200.
3. Add an employee and reload.
4. Upload sample HR policy and ask a question.
5. Start a second launcher; expect port conflict without killing the first.
6. Stop the launcher and verify both ports are released.
7. Run Python regression tests and dotnet build.

This change completes the startup implementation only. Pluggy and provider contracts now route the existing LLM, retrieval and workflow providers. UI service health remains pending.

## Provider registry
GET /api/capabilities lists enabled providers. Set DISHARI_DISABLED_PROVIDERS before startup to a comma-separated list such as llm:ollama,workflow:dry_run. Restart to apply changes. Existing request provider names remain unchanged. Run python -m pytest -q from the activated environment. No untrusted plugins are loaded automatically.
