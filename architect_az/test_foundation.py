import importlib
import pytest
from fastapi.testclient import TestClient

studio = importlib.import_module("architect_az.app")

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "DATA", tmp_path)
    monkeypatch.setenv("STUDIO_TOKEN", "test-only-token")
    return TestClient(studio.app, headers={"Authorization":"Bearer test-only-token"})

@pytest.mark.parametrize("project", ["ai", "nonai"])
def test_complete_workflow(client, project):
    assert client.get("/").status_code == 200
    response = client.post("/runs", json={"project":project,"requirement":"Reference acceptance test"})
    assert response.status_code == 200
    state = response.json()
    url = "/runs/" + state["id"]
    for _ in range(20):
        if state["status"] == "complete":
            break
        assert state["status"] != "failed", state
        if state["status"] == "awaiting_approval":
            assert client.post(url+"/advance").status_code == 409
            response = client.post(url+"/approve")
        else:
            response = client.post(url+"/advance")
        assert response.status_code == 200, response.text
        state = response.json()
        assert client.get(url).json() == state
    assert state["status"] == "complete", state
    assert state["evidence"]["Git commit"]["commit"]
    assert "passed" in state["evidence"]["Test"]
    with studio.db() as connection:
        assert connection.execute("SELECT count(*) AS total FROM memory WHERE project=?", (project,)).fetchone()["total"] == 2

def test_auth_and_validation(client):
    assert TestClient(studio.app).post("/runs",json={"project":"ai","requirement":"x"}).status_code == 401
    assert client.post("/runs",json={"project":"invalid","requirement":"x"}).status_code == 400

def test_cancel(client):
    s=client.post("/runs",json={"project":"ai","requirement":"cancel test"}).json()
    url="/runs/"+s["id"]
    assert client.post(url+"/cancel").json()["status"]=="cancelled"
    assert client.post(url+"/advance").status_code==409

def test_dead_letter_replay(client, monkeypatch):
    s=client.post("/runs",json={"project":"ai","requirement":"retry test"}).json()
    url="/runs/"+s["id"]
    from architect_az import checkpoints
    original=checkpoints.invoke
    def fail(builder, graph, state):
        return {**state,"status":"failed","events":state["events"]+[{"stage":"Requirements","status":"failed"}]}
    monkeypatch.setattr(checkpoints,"invoke",fail)
    for _ in range(3):
        assert client.post(url+"/advance").json()["status"]=="failed"
    assert client.post(url+"/advance").json()["status"]=="dead_letter"
    assert client.post(url+"/replay").json()["status"]=="ready"
    monkeypatch.setattr(checkpoints,"invoke",original)
    assert client.post(url+"/advance").json()["step"]==1
