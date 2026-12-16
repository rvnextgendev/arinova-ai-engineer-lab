"""Tests explicitly opt into feature flags; never inherit interactive demo settings."""
import os
import pytest

@pytest.fixture(autouse=True)
def isolated_demo_flags(monkeypatch, tmp_path):
    for name in ("DISHARI_DEMO_LOGIN", "DISHARI_REQUIRE_APPROVAL",
                 "DISHARI_CHECKPOINTS", "DISHARI_MCP_AUTO",
                 "DISHARI_LEARNING_V06", "DISHARI_LEARNING_CAPTURE",
                 "DISHARI_LEARNING_APPLY", "DISHARI_REVIEW_MODE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DISHARI_COST_DB", str(tmp_path/"cost.db"))
    monkeypatch.setenv("DISHARI_EVENTS_DB", str(tmp_path/"events.db"))
    monkeypatch.setenv("DISHARI_HUMAN_REVIEW_DB", str(tmp_path/"human-review.db"))
    monkeypatch.delenv("DISHARI_MONITORING", raising=False)
    monkeypatch.delenv("DISHARI_COST_TRACKING", raising=False)
