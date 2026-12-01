from fastapi.testclient import TestClient
from factory.app import app
from factory.providers import registry

def test_discovery():
    assert set(registry.names('llm')) == {'extractive','ollama'}
    assert set(registry.names('retrieval')) == {'lexical','local_hybrid'}
    assert set(registry.names('workflow')) == {'local','dry_run'}

def test_disabled(monkeypatch):
    monkeypatch.setenv('DISHARI_DISABLED_PROVIDERS','llm:extractive,workflow:local')
    client=TestClient(app)
    assert 'extractive' not in client.get('/api/providers').json()
    assert client.post('/api/ask',json={'question':'leave','provider':'extractive'}).status_code==400
    assert client.post('/api/engine/run/unknown?provider=local').status_code==400

def test_capabilities():
    assert 'local_hybrid' in TestClient(app).get('/api/capabilities').json()['retrieval']
