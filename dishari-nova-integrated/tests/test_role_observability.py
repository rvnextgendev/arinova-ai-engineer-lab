"""Role scope, real persisted usage, and denied direct requests."""
import pytest
from fastapi.testclient import TestClient
from factory.app import app
from factory import demo_auth as auth, cost_intelligence as costs
from factory.telemetry import emit

BASE = "http://127.0.0.1:8795"
API = "/api/cost-intelligence/"
HEADERS = {"Origin": BASE, "X-Nova-Observability": "1"}
SCOPES = {
    "manager": {"quality", "cost"}, "management": {"quality", "cost"},
    "developer": {"quality", "performance"}, "qa": {"quality", "validation"},
    "devops": {"quality", "performance", "health"},
    "release": {"quality", "validation", "health"},
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DISHARI_DEMO_LOGIN", "1")
    monkeypatch.setenv("DISHARI_REVIEW_MODE", "1")
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB", str(tmp_path/"roles.db"))
    auth._attempts.clear()
    with TestClient(app, base_url=BASE, client=("127.0.0.1", 1234)) as c:
        yield c
    auth._attempts.clear()


def login(c, role):
    r = c.post("/api/demo-auth/login", json={"username": role, "password": role}, headers=HEADERS)
    assert r.status_code == 200, r.text
    assert "HttpOnly" in r.headers["set-cookie"]
    assert "samesite=strict" in r.headers["set-cookie"].lower()


@pytest.mark.parametrize("role,scopes", SCOPES.items())
def test_role_menu_and_live_aggregate(client, monkeypatch, role, scopes):
    costs.set_price("ollama", "local-model", 1, 2)
    costs.record("ollama", "local-model", "codegen", 100, 20, 25, job_id="a"*32)
    emit("codegen", "direct", "passed", 100, "a"*32)
    emit("phase", "evaluate", "passed", 20, "a"*32)
    emit("phase", "generate", "passed", 20, "a"*32)
    emit("phase", "private-feature", "passed", 20, "a"*32)
    from factory import observability_api
    monkeypatch.setattr(observability_api, "infrastructure", lambda: {"checks": {"docker_daemon":"ready"}})
    assert client.get("/").url.path == "/login"
    assert client.get(API+"role-summary").status_code == 401
    assert client.get("/telemetry-architecture").url.path == "/login"
    login(client, role)
    me = client.get("/api/demo-auth/me").json()
    assert me["role"] == role and set(me["observability_scopes"]) == scopes
    assert "Observability & Cost Intelligence" in me["menus"] and "*" not in me["menus"]
    html = client.get("/observability-intelligence")
    assert html.status_code == 200 and "roleScope" in html.text and 'id="inputRate"' not in html.text
    assert 'href="/telemetry-architecture"' in html.text
    explainer = client.get("/telemetry-architecture")
    assert explainer.status_code == 200
    assert explainer.headers["Cache-Control"] == "no-store"
    assert "illustrative data" in explainer.text
    assert all(f'data-node="{node}"' in explainer.text for node in
               ("app", "exporter", "alloy", "pushgateway", "loki", "tempo", "prometheus", "grafana"))
    assert client.post("/telemetry-architecture", headers=HEADERS).status_code == 403
    assert client.get("/telemetry-architecture", headers={"Host":"untrusted.example"}).status_code == 403
    response = client.get(API+"role-summary?role=admin")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["role"] == role and set(body["permissions"]) == scopes
    assert body["quality"]["codegen"]["passed"] == 1
    assert ("cost" in body) == ("cost" in scopes)
    assert ("models" in body) == ("performance" in scopes)
    assert ("phases" in body) == bool(scopes & {"performance","validation"})
    if "cost" in scopes:
        assert body["cost"]["totals"]["input_tokens"] == 100
        assert body["cost"]["totals"]["known_cost_usd"] == pytest.approx(.00014)
    if "performance" in scopes:
        assert body["models"][0]["output_tokens"] == 20
        assert "known_cost_usd" not in body["models"][0]
    if "validation" in scopes:
        assert all(row["name"] != "generate" for row in body["phases"])
    assert "a"*32 not in response.text and "private-feature" not in response.text
    assert client.get(API+"role-health").status_code == (200 if "health" in scopes else 403)
    for path in (API+"summary", API+"jobs/"+"a"*32, API+"health", "/requirement-review", "/api/providers"):
        assert client.get(path).status_code == 403, path
    for path in (API+"pricing", API+"budget", "/api/codegen/start", "/api/requirement-review/approve"):
        assert client.post(path, json={}, headers=HEADERS).status_code == 403, path
    assert client.post("/api/demo-auth/logout", headers=HEADERS).status_code == 200
    assert client.get(API+"role-summary").status_code == 401


def test_admin_existing_access_and_origin(client):
    login(client, "admin")
    assert client.get("/api/demo-auth/me").json()["menus"] == ["*"]
    assert client.get(API+"summary").status_code == 200
    assert client.get("/telemetry-architecture").status_code == 200
    assert 'href="/telemetry-architecture"' in client.get("/observability-intelligence").text
    assert 'id="inputRate"' in client.get("/observability-intelligence").text
    assert client.get(API+"role-summary").status_code == 403
    assert client.get("/requirement-review").status_code == 200
    assert client.post(API+"budget", json={"monthly_usd": 10}, headers=HEADERS).status_code == 200
    assert client.post(API+"budget", json={"monthly_usd": 20}, headers={**HEADERS,"Origin":"https://untrusted.example"}).status_code == 403
    assert client.get("/", headers={"Host":"untrusted.example"}).status_code == 403
    assert client.post("/api/demo-auth/logout", headers=HEADERS).status_code == 200
    assert client.get(API+"summary").status_code == 401
