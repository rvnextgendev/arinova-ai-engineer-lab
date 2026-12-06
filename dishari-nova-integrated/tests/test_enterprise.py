import pytest
from factory.enterprise import Plan, resolve_plan

def test_customer_rag():
    result = resolve_plan(Plan(tenant="customer_a"))
    assert result["providers"]["application_rag"] == "customer_api"
    assert "application_rag" in result["blockers"]
    assert result["execution_authorized"] is False

def test_traditional():
    result = resolve_plan(Plan(tenant="internal", application_type="traditional"))
    assert result["providers"]["application_rag"] == "disabled"
    assert result["providers"]["factory_llm"] == "extractive"

def test_unknown_provider():
    with pytest.raises(ValueError):
        resolve_plan(Plan(tenant="internal", overrides={"source_control": "unknown"}))

def test_unknown_tenant():
    with pytest.raises(ValueError):
        resolve_plan(Plan(tenant="unknown"))
