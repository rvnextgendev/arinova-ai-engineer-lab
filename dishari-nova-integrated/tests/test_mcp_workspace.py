import asyncio
import subprocess
from factory.mcp_client import validate

def test_mcp_target_workspace(tmp_path):
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    (tmp_path / "employee.py").write_text("def search():\n    return []\n")
    (tmp_path / "service.py").write_text("import employee\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    events = []
    result = asyncio.run(validate(root=tmp_path, task="employee search", on_event=lambda name, status, details: events.append((name, status, details))))
    assert result["status"] == "passed", result
    assert [(name, status) for name, status, _ in events] == [(name, status) for name in ("initialize", "tools/list", "repository_inventory", "change_impact") for status in ("running", "passed")]
    assert all(details["ms"] >= 0 for _, status, details in events if status == "passed")
    assert result["status"] == "passed", result
    assert set(result["files"]) == {"employee.py", "service.py"}
    impact = next(s["result"] for s in result["steps"] if s["step"] == "change_impact")
    assert impact["changed"] == "employee.py"
    assert "service.py" in impact["potential_dependents"]


def test_mcp_generated_workspace_without_git(tmp_path):
    (tmp_path / "calculator.py").write_text("def add(a,b):\n    return a+b\n")
    (tmp_path / "test_calculator.py").write_text("import calculator\n")
    (tmp_path / ".env").write_text("SECRET=example")
    result = asyncio.run(validate(root=tmp_path, path="calculator.py", generated=True))
    assert result["status"] == "passed", result
    assert set(result["files"]) == {"calculator.py", "test_calculator.py"}
    step = next(s for s in result["steps"] if s["step"] == "repository_inventory")
    assert "generated workspace" in step["scope"]
    impact = next(s["result"] for s in result["steps"] if s["step"] == "change_impact")
    assert "test_calculator.py" in impact["potential_dependents"]
