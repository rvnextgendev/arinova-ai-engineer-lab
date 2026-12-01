# Regression validation

## Local Windows
Use a disposable checkout or test data: browser checks insert a synthetic employee and index a synthetic document into the running application. Stop existing services before launching.
1. git pull --ff-only origin feature/nova-sprint1-foundation
2. From dishari-nova-integrated run: powershell -ExecutionPolicy Bypass -File .\setup.ps1 -NoBrowser
3. In a second terminal in the same directory run: powershell -ExecutionPolicy Bypass -File .\validate.ps1
4. To run only syntax, Python regression and .NET build checks: powershell -ExecutionPolicy Bypass -File .\validate.ps1 -SkipBrowser
5. Stop services: powershell -ExecutionPolicy Bypass -File .\stop.ps1
6. Verify ports: Get-NetTCPConnection -LocalPort 8795,5080 -State Listen -ErrorAction SilentlyContinue

## CI
Open GitHub Actions, Dishari Nova CI, select the Sprint 1 branch run. Inspect Python, dotnet and windows-e2e jobs. Download windows-validation-logs if startup fails. Manual workflow dispatch may require the workflow to exist on the default branch.

## Scope
Browser checks cover Provider Studio, service health, framework discovery, TXT upload, extractive answer, employee creation and listing. Existing Python tests cover local workflows and providers. Live Ollama, PostgreSQL query execution, restart races, all browser scenarios and production security are not validated by these checks. Test scripts committed; results must be verified from actual runs.
