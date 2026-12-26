import subprocess
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI
from factory import codegen as c

@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "ROOT", tmp_path / "jobs")
    c.ROOT.mkdir()
    monkeypatch.setattr(c, "JOBS", {})
    monkeypatch.setenv("DISHARI_GITHUB_OWNER", "demo")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "CI")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "ci@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "CI")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "ci@example.invalid")
    app = FastAPI()
    app.include_router(c.router)
    return TestClient(app)

def job(mode="new"):
    j = dict(id="abc123", status="running", model="llama3.2:3b", mode=mode, repository="employee-demo", base_branch="main", events=[], engine="openhands", fallback=False, engine_attempts=0, max_engine_attempts=4, timeout_seconds=600)
    c.JOBS[j["id"]] = j
    (c.ROOT/j["id"]).mkdir()
    return j

def test_invalid_target(env):
    assert env.post("/api/codegen/jobs", json={"requirements":"make app", "mode":"new","repository":"../bad"}).status_code == 400

def test_repair_and_approval(env, monkeypatch):
    j = job()
    phases = []
    monkeypatch.setattr(c.harness, "preflight", lambda *args: {"docker": "passed"})
    monkeypatch.setattr(c.v04, "acceptance", lambda *args: (None, None))
    monkeypatch.setattr(c.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0))
    def worker(j, phase, script, args, network):
        if phase == "generate":
            assert args[0] == j["model"]
        phases.append(phase)
        c.event(j, phase, output="test failure")
        if phase == "generate":
            (c.ROOT/j["id"]/"app.py").write_text("x=1")
        return int(phases == ["generate","evaluate"])
    monkeypatch.setattr(c, "run_container", worker)
    c.execute(j, "make app")
    assert phases == ["generate","evaluate","generate","evaluate"]
    assert j["status"] == "passed"
    assert env.post("/api/codegen/jobs/abc123/deliver",json={"approve":False}).status_code == 409
    (c.ROOT/j["id"]/"app.py").write_text("x=2")
    assert env.post("/api/codegen/jobs/abc123/deliver",json={"approve":True}).status_code == 502

def test_failed_gate(env, monkeypatch):
    j = job()
    def worker(j, phase, script, args, network):
        c.event(j, phase, output="failure")
        return int(phase == "evaluate")
    monkeypatch.setattr(c,"run_container",worker)
    c.execute(j,"make app")
    assert j["status"] == "failed"
    assert env.post("/api/codegen/jobs/abc123/deliver",json={"approve":True}).status_code == 409

def test_existing_real_git(env, tmp_path, monkeypatch):
    bare = tmp_path/"remote.git"
    seed = tmp_path/"seed"
    c.command(["git","init","--bare",str(bare)])
    c.command(["git","init","-b","main",str(seed)])
    (seed/"app.py").write_text("x=1")
    c.command(["git","add","app.py"],seed)
    c.command(["git","commit","-m","seed"],seed)
    c.command(["git","push",str(bare),"main"],seed)
    original = c.command
    def command(args,cwd=None):
        if args[:3] == ["gh","repo","clone"]:
            return original(["git","clone","--branch","main",str(bare),args[4]])
        return original(args,cwd)
    monkeypatch.setattr(c,"command",command)
    j=job("existing")
    c.prepare_existing(j)
    assert (c.ROOT/j["id"]/"app.py").read_text()=="x=1"
    (c.ROOT/j["id"]/"app.py").write_text("x=2")
    j.update(status="passed",digest=c.source_digest(c.ROOT/j["id"]), harness={"changes": {"added": [], "modified": ["app.py"], "deleted": []}})
    response=env.post("/api/codegen/jobs/abc123/deliver",json={"approve":True})
    assert response.status_code==200, response.text
    assert original(["git","--git-dir",str(bare),"show","factory/abc123:app.py"])=="x=2"
    assert original(["git","--git-dir",str(bare),"show","main:app.py"])=="x=1"

def test_worker_scripts_compile():
    compile(c.WORKER,"worker","exec")
    compile(c.CHECK,"check","exec")


def test_local_worker_disables_reasoning():
    import ast
    tree = ast.parse(c.WORKER)
    call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "LLM")
    options = {k.arg: k.value for k in call.keywords}
    assert ast.literal_eval(options["reasoning_effort"]) == "none"
    assert ast.literal_eval(options["enable_encrypted_reasoning"]) is False


def test_explicit_model_selection(env, monkeypatch):
    monkeypatch.setattr(c, "MODEL", "qwen2.5-coder:7b")
    class DeferredThread:
        def __init__(self, *args, **kwargs): pass
        def start(self): pass
    from types import SimpleNamespace
    monkeypatch.setattr(c, "threading", SimpleNamespace(Thread=DeferredThread))
    response = env.post("/api/codegen/jobs", json={"requirements":"make app", "model":"llama3.2:3b"})
    assert response.status_code == 202
    assert response.json()["model"] == "llama3.2:3b"
    assert c.JOBS[response.json()["id"]]["model"] == "llama3.2:3b"


def test_unknown_model_rejected(env):
    assert env.post("/api/codegen/jobs", json={"requirements":"make app", "model":"unknown"}).status_code == 400


def test_live_monitor_status(env):
    import time
    j = job()
    j.update(stage="generate", started_at=time.time()-5, live_log="agent output")
    (c.ROOT/j["id"]/"app.py").write_text("x=1")
    data = env.get("/api/codegen/jobs/abc123").json()
    assert data["stage"] == "generate"
    assert data["live_log"] == "agent output"
    assert data["elapsed_seconds"] >= 5
    assert data["file_count"] == 1


def test_worker_live_output(env, monkeypatch):
    import sys
    import threading
    import time
    j = job()
    original = subprocess.Popen
    def local_process(cmd, **kwargs):
        return original([sys.executable, "-u", "-c", "import sys,time; sys.stdin.read(); print('live marker', flush=True); time.sleep(2)"], **kwargs)
    monkeypatch.setattr(c.subprocess, "Popen", local_process)
    result = []
    t = threading.Thread(target=lambda: result.append(c.run_container(j,"generate","pass",[],"bridge")))
    t.start()
    try:
        deadline = time.monotonic()+5
        while "live marker" not in j.get("live_log","") and time.monotonic()<deadline:
            time.sleep(.05)
        assert "live marker" in j["live_log"]
        assert t.is_alive()
    finally:
        t.join(10)
    assert result == [0]
    assert j["container"] is None


@pytest.mark.parametrize("trigger",["generation_failed","validation_failed"])
def test_policy_switch_executes_second_model(env,monkeypatch,trigger):
    from factory import model_routing as routing
    first,second="llama3.2:3b","qwen2.5-coder:7b"
    p=routing.default_policy()
    p.rules[-1].models=[first,second]
    route=routing.plan("make app",p,[first,second],7)
    j=job("local")
    j.update(model_route=route,model_switches=0,fallback=True,max_engine_attempts=2,engine="direct")
    calls=[]
    monkeypatch.setattr(routing,"installed_models",lambda:[first,second])
    monkeypatch.setattr(c.harness,"preflight",lambda *args:{"docker":"passed"})
    monkeypatch.setattr(c.v04,"acceptance",lambda *args:(None,None))
    monkeypatch.setattr(c.subprocess,"run",lambda *args,**kwargs:subprocess.CompletedProcess(args,0))
    def worker(j,phase,script,args,network):
        if phase=="generate":
            calls.append(args[0])
            (c.ROOT/j["id"]/"app.py").write_text("x=1")
            if trigger=="generation_failed" and len(calls)==1:
                return 1
        if phase=="evaluate" and trigger=="validation_failed" and len(calls)==1:
            return 1
        return 0
    monkeypatch.setattr(c,"run_container",worker)
    c.execute(j,"make app")
    assert j["status"]=="passed",j["events"]
    assert calls==[first,second]
    assert j["engine_attempts"]==2 and j["model_switches"]==1
    assert any(e.get("reason")==trigger and e.get("to_model")==second for e in j["events"])



@pytest.mark.parametrize("invalid", [True, False])
def test_governed_workspace_gate_before_pass(env, monkeypatch, invalid):
    from factory import human_review
    from fastapi import HTTPException
    j = job()
    j.update(governed_lifecycle=True, started_at=0)
    phases = []
    monkeypatch.setattr(c.harness, "preflight", lambda *args: {"docker": "passed"})
    monkeypatch.setattr(c.v04, "acceptance", lambda *args: (None, None))
    monkeypatch.setattr(c.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0))

    def worker(j, phase, script, args, network):
        phases.append(phase)
        if phase == "generate":
            root = c.ROOT/j["id"]
            (root/"square_root.py").write_text("def square_root(n): return n ** 0.5")
            (root/"test_square_root.py").write_text("import unittest")
            (root/"README.md").write_text("Test with unittest.")
            (root/".aider.input.history").write_text("hidden history")
            (root/"__pycache__").mkdir()
            (root/"__pycache__"/"square_root.pyc").write_bytes(b"cache")
            if invalid:
                for name in ("4.0", "return math.sqrt(number)", "$ python test_square_root.py"):
                    (root/name).write_text("unexpected output")
        return 0

    monkeypatch.setattr(c, "run_container", worker)
    c.execute(j, "make Python square root app")
    if invalid:
        assert phases == ["generate"]
        assert j["status"] == "failed"
        assert j["harness"]["validation"] == "failed"
        assert j["harness"]["failure_category"] == "validation"
        assert "digest" not in j
        detail = j["harness"]["review_compatibility"]["detail"]
        for name in ("4.0", "return math.sqrt(number)", "$ python test_square_root.py"):
            assert name in detail
            assert (c.ROOT/j["id"]/name).exists()  # evidence stays intact
        with pytest.raises(HTTPException) as exc:
            human_review.snapshot_files(j["id"])
        assert exc.value.status_code == 409
        assert exc.value.detail == detail
    else:
        assert phases == ["generate", "evaluate"]
        assert j["status"] == "passed"
        assert j["harness"]["review_compatibility"]["status"] == "passed"
        assert j["digest"] == c.source_digest(c.ROOT/j["id"])
        assert set(human_review.snapshot_files(j["id"])) == {"square_root.py", "test_square_root.py", "README.md"}


def test_governed_workspace_gate_rechecks_after_worker(env, monkeypatch):
    j = job()
    j.update(governed_lifecycle=True, started_at=0)
    monkeypatch.setattr(c.harness, "preflight", lambda *args: {"docker": "passed"})
    monkeypatch.setattr(c.v04, "acceptance", lambda *args: (None, None))
    monkeypatch.setattr(c.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args, 0))
    def worker(j, phase, script, args, network):
        (c.ROOT/j["id"]/("app.py" if phase=="generate" else "4.0")).write_text("x=1")
        return 0
    monkeypatch.setattr(c, "run_container", worker)
    c.execute(j, "make app")
    assert j["status"] == "failed"
    assert j["harness"]["review_compatibility"]["status"] == "failed"
    assert "digest" not in j


def test_review_path_diagnostics_redact_and_escape():
    from factory import human_review as review
    assert review.valid_review_path("src/square_root.py")
    assert not review.valid_review_path("return math.sqrt(number)")
    assert not review.valid_review_path("token-abc.py")
    msg = review.review_path_details(["token-abc.py", "malformed\nname.py"])
    assert "token-abc" not in msg
    assert "\n" not in msg
    assert "\\n" in msg
    assert c.harness.classify("Workspace review validation failed: timeout.0") == "validation"
