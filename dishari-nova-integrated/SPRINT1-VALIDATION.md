# Sprint 1 validation

Run from dishari-nova-integrated on Windows with Python 3.11 and compatible .NET SDK/runtime.

- powershell -ExecutionPolicy Bypass -File .\setup.ps1
- In another terminal: powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Status
- Stop: powershell -ExecutionPolicy Bypass -File .\stop.ps1
- Restart: powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Restart

Restart only stops recorded processes with matching PID, executable and start time. Old manually started services must be stopped separately. Avoid concurrent launchers. Wait for the previous launcher to exit before restarting.

Open http://localhost:8795 and choose Providers. Refresh capabilities, health and technology discovery. Provider selections in AI Assistant and Engineering are populated from the registry. Disable providers using DISHARI_DISABLED_PROVIDERS before starting; UI does not persist enable/disable settings.

GET /api/health checks HTTP endpoints and PostgreSQL TCP connectivity, not database authentication. GET /api/technology detects the sample project framework, installed .NET SDKs, Python version and Java/Node executable availability.

Regression:
    .\.venv\Scripts\python.exe -m pytest -v
    dotnet build .\examples\employee\Employee.csproj

Manually verify employee creation, document upload and question answering, all four approved workflow scenarios, disabled providers, restart, unrelated port conflict and shutdown. Review GitHub Actions for CI results.

Implementation committed; Windows execution, browser checks, full regression and CI results not verified. This is a local single-user POC, not production service supervision.
