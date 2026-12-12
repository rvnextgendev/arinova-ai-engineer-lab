import asyncio
import subprocess
from factory.mcp_client import validate

def test_mcp_target_workspace(tmp_path):
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    (tmp_path / "employee.py").write_text("def search():\n    return []\n")
    (tmp_path / "service.py").write_text("import employee\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    result = asyncio.run(validate(root=tmp_path, task="employee search"))
    assert result["status"] == "passed", result
    assert set(result["files"]) == {"employee.py", "service.py"}
    impact = next(s["result"] for s in result["steps"] if s["step"] == "change_impact")
    assert impact["changed"] == "employee.py"
    assert "service.py" in impact["potential_dependents"]
