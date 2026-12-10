import pytest
from fastapi.testclient import TestClient
from factory.app import app
from factory.skills import route, CATALOG

def ids(result):
    return {x["skill"]["id"] for x in result["selected"]}

def test_catalog_unique():
    assert len({s.id for s in CATALOG}) == len(CATALOG)

def test_routing():
    result = route("Build ASP.NET Core and Angular with PostgreSQL")
    assert {"dotnet", "angular", "database", "testing"} <= ids(result)
    assert "python" not in ids(result)
    assert not result["execution_enabled"]

def test_rag():
    assert {"rag", "database", "python"} <= ids(route("Python RAG with pgvector"))

def test_unspecified():
    assert route("Build an employee portal")["technology_unspecified"]

def test_blank():
    with pytest.raises(ValueError):
        route("   ")

def test_api():
    client = TestClient(app)
    assert client.get("/api/skills/catalog").status_code == 200
    assert client.post("/api/skills/route", json={"requirement": "Python API"}).status_code == 200
    assert client.post("/api/skills/route", json={"requirement": " "}).status_code == 400
