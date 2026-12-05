import pytest
from fastapi import HTTPException
from factory import codegen
from factory.engines import DIRECT, AIDER

def test_engine_selection():
    assert codegen.select_engine("auto", "local") == "direct"
    assert codegen.select_engine("auto", "existing") == "openhands"
    assert codegen.select_engine("aider", "existing") == "aider"
    with pytest.raises(HTTPException):
        codegen.select_engine("direct", "existing")
    with pytest.raises(HTTPException):
        codegen.select_engine("unknown", "local")

@pytest.mark.parametrize("engine,script", [("direct", DIRECT), ("aider", AIDER), ("openhands", codegen.WORKER)])
def test_worker_dispatch(monkeypatch, engine, script):
    compile(script, "<worker>", "exec")
    calls = []
    monkeypatch.setattr(codegen, "run_container", lambda *args: calls.append(args) or 0)
    job = {"engine": engine, "model": "llama3.2:3b", "events": []}
    codegen.generate(job, "Create calculator")
    assert calls[0][2] == script
    assert calls[0][3] == ["llama3.2:3b", "Create calculator"]
