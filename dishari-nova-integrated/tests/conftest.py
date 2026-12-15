"""Tests explicitly opt into feature flags; never inherit interactive demo settings."""
import os
import pytest

@pytest.fixture(autouse=True)
def isolated_demo_flags(monkeypatch):
    for name in ("DISHARI_DEMO_LOGIN", "DISHARI_REQUIRE_APPROVAL",
                 "DISHARI_CHECKPOINTS", "DISHARI_MCP_AUTO",
                 "DISHARI_LEARNING_V06", "DISHARI_LEARNING_CAPTURE",
                 "DISHARI_LEARNING_APPLY", "DISHARI_REVIEW_MODE"):
        monkeypatch.delenv(name, raising=False)
