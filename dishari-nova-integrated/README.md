# Dishari Nova integrated local lab
From repository root: cd dishari-nova-integrated; powershell -ExecutionPolicy Bypass -File .\setup.ps1
Requires Python 3.11. Open http://localhost:8795. FastAPI serves the sibling dishari-nova-ui dashboard directly. No archive or copying required.
In another terminal in this folder: dotnet run --project examples/employee/Employee.csproj (requires .NET 8 SDK).
For AI: ollama pull llama3.2; ensure Ollama is running. Offline extractive mode requires no model.
Upload samples/hr-policy.txt and ask about annual leave. Create a project, approve and run checks.
Tests: .\.venv\Scripts\python.exe -m pytest -v
Optional Docker: copy .env.example to .env, replace passwords, then docker compose --profile data up -d postgres or docker compose --profile monitoring up -d grafana. Grafana port 3001. These services are not wired to the app.
Local lab only: no production auth, semantic embeddings, legacy migration or deployment. Backstage, Kestra, LangGraph, MCP, Deep Agents, Keycloak and OPA pending. Use synthetic data only.

## Real code generation POC (local only)
Requires Docker Desktop, the existing arinova-openhands-worker image with OpenHands SDK and tools, and host Ollama. This integration has not yet been exercised against a live model.
```powershell
ollama pull qwen2.5-coder:7b
docker image inspect arinova-openhands-worker
docker run --rm --entrypoint python arinova-openhands-worker -c "from openhands.sdk import LLM, Agent, Conversation, Tool; from openhands.tools.terminal import TerminalTool; from openhands.tools.file_editor import FileEditorTool; print('SDK imports OK')"
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```
Open http://127.0.0.1:8795 and select Code Generation. Start with the default small standard-library Python task. Polling shows stage events and generated files; container output is collected after each phase, not streamed. A passed result requires Python compilation and at least one passing discovered unittest suite. Generated tests are not independent acceptance tests.
The worker uses host.docker.internal:11434; ensure Docker can reach Ollama. Set DISHARI_OPENHANDS_IMAGE or DISHARI_CODEGEN_MODEL before startup to override defaults. Workspaces are under the OS temp directory/dishari-codegen unless DISHARI_CODEGEN_DIR is set. Job metadata is in memory. Generation has a 15-minute deadline; evaluation has 90 seconds. Generation uses Docker bridge networking; evaluation has no network. No repository or credential mounts. This is a trusted local demo, not a hardened multi-tenant sandbox. Do not expose it to other users or use customer data. No automatic git push, repair loop, independent judge or OpenTelemetry export yet.

## Internal GitHub delivery POC
Install Git and GitHub CLI, then run gh auth login, gh auth setup-git, and configure git user.name and user.email. Before starting setup.ps1 set $env:DISHARI_GITHUB_OWNER = "rvnextgendev". Use a dedicated test account or narrowly scoped credentials where possible.
In Code Generation select Local, New internal private repository, or Enhance existing internal repository. Enter repository name only. Existing mode clones the selected base branch before generation. After passing compilation and unittest evaluation, inspect source and approve push. New mode creates a private repo and pushes main; existing mode pushes factory/<job-id> without merging. Open a pull request manually. Up to two repair attempts use actual evaluation output.
Limitations: trusted local standard-library Python demos only; no production security gate, no independent acceptance tests, no automatic PR, no deletion propagation, only allowlisted text source types are delivered, no persistent job registry, no customer support. Delivery can partially succeed (e.g. repo created but push failed); inspect GitHub and checkout before retrying. End-to-end runtime verification pending. Do not use real customer or sensitive source. Git credentials remain on host; agent generation network is not hardened.
