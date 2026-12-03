import asyncio
import pytest
from architect_az import integrations

def test_real_mcp():
    result=asyncio.run(integrations.mcp_inventory())
    assert "capabilities" in result["tools"]
    assert not result["result"].get("isError")

def test_unknown_provider(monkeypatch):
    monkeypatch.setenv("STUDIO_LLM_PROVIDER","invalid")
    with pytest.raises(ValueError):
        integrations.chat([])

def test_openhands_disabled(monkeypatch,tmp_path):
    monkeypatch.delenv("STUDIO_ENABLE_OPENHANDS",raising=False)
    with pytest.raises(RuntimeError):
        integrations.openhands(tmp_path,"test")
