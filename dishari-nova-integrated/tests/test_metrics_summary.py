from factory.telemetry import emit, metrics_summary

def test_metrics_empty_and_persistent(tmp_path, monkeypatch):
    monkeypatch.setenv("DISHARI_EVENTS_DB", str(tmp_path / "metrics.db"))
    assert metrics_summary()["codegen"]["rate_pct"] is None
    emit("codegen", "direct", "passed", 100, "one")
    emit("codegen", "direct", "failed", 200, "two")
    emit("codegen", "direct", "cancelled", 50, "three")
    emit("evaluation", "harness", "pending", 0, "three")
    emit("evaluation", "harness", "passed", 0, "one")
    emit("test", "sandbox:injection", "FAIL", 2)
    emit("request", "GET /api/example", "200", 5)
    result = metrics_summary()
    assert result["codegen"] == {"passed": 1, "failed": 1, "rate_pct": 50.0}
    assert result["evaluation"]["rate_pct"] == 100.0
    assert result["review_checks"]["rate_pct"] == 0.0
    assert result["breakdown"]["codegen"]["cancelled"]["count"] == 1
    assert result["breakdown"]["codegen"]["passed"]["mean_ms"] == 100
    assert "request" not in result["breakdown"]
    assert metrics_summary() == result


def test_learning_token_bootstrap(monkeypatch):
    import json
    import os
    import pytest
    from starlette.requests import Request
    from fastapi import HTTPException
    from factory.review import assign_learning_token
    from factory.learning_api_v06 import authorize

    def request(origin="http://127.0.0.1:8795", client="127.0.0.1", bootstrap="1"):
        return Request({"type": "http", "method": "POST", "scheme": "http",
            "path": "/api/review/learning-token", "root_path": "",
            "server": ("127.0.0.1", 8795), "client": (client, 1234),
            "headers": [(b"host", b"127.0.0.1:8795"),
                        (b"origin", origin.encode()),
                        (b"x-learning-bootstrap", bootstrap.encode())]})

    monkeypatch.delenv("DISHARI_LEARNING_TOKEN", raising=False)
    monkeypatch.setenv("DISHARI_LEARNING_V06", "0")
    monkeypatch.setenv("DISHARI_REVIEW_MODE", "0")
    with pytest.raises(HTTPException):
        assign_learning_token(request())
    monkeypatch.setenv("DISHARI_REVIEW_MODE", "1")
    for invalid in (request(origin="https://example.com"), request(client="192.0.2.1"), request(bootstrap="")):
        with pytest.raises(HTTPException):
            assign_learning_token(invalid)
    assert not os.getenv("DISHARI_LEARNING_TOKEN")
    response = assign_learning_token(request())
    token = json.loads(response.body)["token"]
    assert len(token) >= 32
    assert response.headers["cache-control"] == "no-store"
    authorize(token)
    assert json.loads(assign_learning_token(request()).body)["token"] == token
    with pytest.raises(HTTPException):
        authorize("wrong")
