# Dishari Nova integrated local lab
From repository root: cd dishari-nova-integrated; powershell -ExecutionPolicy Bypass -File .\setup.ps1
Requires Python 3.11. Open http://localhost:8795. FastAPI serves the sibling dishari-nova-ui dashboard directly. No archive or copying required.
In another terminal in this folder: dotnet run --project examples/employee/Employee.csproj (requires .NET 8 SDK).
For AI: ollama pull llama3.2; ensure Ollama is running. Offline extractive mode requires no model.
Upload samples/hr-policy.txt and ask about annual leave. Create a project, approve and run checks.
Tests: .\.venv\Scripts\python.exe -m pytest -v
Optional Docker: copy .env.example to .env, replace passwords, then docker compose --profile data up -d postgres or docker compose --profile monitoring up -d grafana. Grafana port 3001. These services are not wired to the app.
Local lab only: no production auth, semantic embeddings, real code generation, legacy migration or deployment. Backstage, Kestra, OpenHands, LangGraph, MCP, Deep Agents, Keycloak and OPA pending. Use synthetic data only.
