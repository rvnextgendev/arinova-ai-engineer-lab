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
