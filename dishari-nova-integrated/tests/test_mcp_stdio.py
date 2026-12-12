import asyncio
from factory.mcp_client import validate

def test_real_mcp_stdio():
    result = asyncio.run(validate())
    assert result["status"] == "passed", result
    steps = {step["step"]: step for step in result["steps"]}
    assert {"repository_inventory", "change_impact"} <= set(steps["tools/list"]["tools"])
    assert steps["repository_inventory"]["file_count"] > 0
    assert steps["change_impact"]["result"]["changed"]
    assert result["transport"] == "stdio"
