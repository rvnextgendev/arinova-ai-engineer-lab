"""Local-only real OpenHands generation. Never mount the source repository or credentials."""
import os, json, subprocess, threading, time, uuid, tempfile
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/codegen")
ROOT = Path(os.getenv("DISHARI_CODEGEN_DIR", str(Path(tempfile.gettempdir()) / "dishari-codegen"))).resolve()
IMAGE = os.getenv("DISHARI_OPENHANDS_IMAGE", "arinova-openhands-worker")
MODEL = os.getenv("DISHARI_CODEGEN_MODEL", "qwen2.5-coder:7b")
LOCK = threading.Lock()
JOBS = {}
WORKER = """
import sys
from openhands.sdk import LLM, Agent, Conversation, Tool
from openhands.tools.terminal import TerminalTool
from openhands.tools.file_editor import FileEditorTool
llm = LLM(model='ollama_chat/' + sys.argv[1], base_url='http://host.docker.internal:11434', api_key='local-ollama', drop_params=True)
agent = Agent(llm=llm, tools=[Tool(name=TerminalTool.name), Tool(name=FileEditorTool.name)])
conversation = Conversation(agent=agent, workspace='/workspace', max_iteration_per_run=30)
conversation.send_message('Create a small Python project in /workspace. Write actual files, including tests using unittest and README. Use only Python standard library. Do not access secrets or external services. Requirement: ' + sys.argv[2])
conversation.run()
"""
CHECK = """
import pathlib, py_compile, subprocess, sys
files = list(pathlib.Path('/workspace').rglob('*.py'))
if not files:
    raise SystemExit('No Python source generated')
for f in files:
    py_compile.compile(str(f), doraise=True)
tests = list(pathlib.Path('/workspace').rglob('test*.py'))
if not tests:
    raise SystemExit('No test files generated')
# unittest returns success for zero tests, so reject that case explicitly.
import unittest
suite = unittest.defaultTestLoader.discover('/workspace', pattern='test*.py')
if suite.countTestCases() == 0:
    raise SystemExit('No discoverable tests')
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
"""
class Requirement(BaseModel):
    requirements: str = Field(min_length=5, max_length=4000)

def snapshot(job):
    with LOCK:
        return {**job, "events": list(job["events"])}

def event(job, message, **extra):
    with LOCK:
        job["events"].append({"time": time.time(), "message": message, **extra})

def run_container(job, phase, script, args, network):
    name = "dishari-" + job["id"] + "-" + phase
    cmd = ["docker", "run", "--rm", "-i", "--name", name, "--network", network,
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "2g",
           "--pids-limit", "128", "--mount", "type=bind,source=" + str(ROOT/job["id"]) + ",target=/workspace",
           "-w", "/workspace", "--entrypoint", "python", IMAGE, "-", *args]
    started = time.monotonic()
    # Use a temporary log file rather than a pipe to avoid deadlocks.
    with tempfile.TemporaryFile() as output:
        try:
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT) as proc:
                proc.communicate(script.encode(), timeout=900 if phase == "generate" else 90)
                code = proc.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
            raise RuntimeError(phase + " timed out")
        finally:
            output.seek(0, 2)
            output.seek(max(0, output.tell()-24000))
            event(job, phase + " output", output=output.read().decode(errors="replace"), seconds=round(time.monotonic()-started, 2))
    return code

def execute(job, requirement):
    try:
        event(job, "Starting real OpenHands agent", model=MODEL)
        if run_container(job, "generate", WORKER, [MODEL, requirement], "bridge") != 0:
            raise RuntimeError("OpenHands process failed; inspect output")
        event(job, "Generation process exited; validating actual files")
        if run_container(job, "evaluate", CHECK, [], "none") != 0:
            raise RuntimeError("Compilation or unit tests failed; inspect output")
        event(job, "Compilation and generated unit tests passed")
        with LOCK:
            job["status"] = "passed"
    except Exception as exc:
        event(job, "Failed", error=str(exc))
        with LOCK:
            job["status"] = "failed"

@router.post("/jobs", status_code=202)
def start(req: Requirement):
    with LOCK:
        if any(j["status"] == "running" for j in JOBS.values()):
            raise HTTPException(409, "One local job at a time")
        ident = uuid.uuid4().hex
        (ROOT/ident).mkdir(parents=True)
        job = {"id": ident, "status": "running", "model": MODEL, "events": []}
        JOBS[ident] = job
    threading.Thread(target=execute, args=(job, req.requirements), daemon=True).start()
    return snapshot(job)

@router.get("/jobs/{ident}")
def status(ident: str):
    job = JOBS.get(ident)
    if not job:
        raise HTTPException(404, "Unknown job")
    result = snapshot(job)
    files = {}
    for p in (ROOT/ident).rglob("*"):
        if len(files) >= 40:
            break
        if p.is_symlink() or not p.is_file() or p.suffix not in {".py", ".md", ".txt", ".json", ".toml"}:
            continue
        if not p.resolve().is_relative_to(ROOT/ident):
            continue
        try:
            with p.open("rb") as f:
                files[str(p.relative_to(ROOT/ident))] = f.read(32000).decode(errors="replace")
        except OSError:
            continue
    result["files"] = files
    return result
