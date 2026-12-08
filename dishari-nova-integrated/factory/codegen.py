"""Local-only real OpenHands generation. Never mount the source repository or credentials."""
import os, json, subprocess, threading, time, uuid, tempfile, re, shutil, hashlib
from pathlib import Path
from .engines import DIRECT, AIDER
from . import engineering_harness as harness
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/codegen")
ROOT = Path(os.getenv("DISHARI_CODEGEN_DIR", str(Path(tempfile.gettempdir()) / "dishari-codegen"))).resolve()
IMAGE = os.getenv("DISHARI_OPENHANDS_IMAGE", "arinova-openhands-worker")
MODEL = os.getenv("DISHARI_CODEGEN_MODEL", "llama3.2:3b")
LOCK = threading.Lock()
JOBS = {}
WORKER = """
import sys
from openhands.sdk import LLM, Agent, Conversation, Tool
from openhands.tools.terminal import TerminalTool
from openhands.tools.file_editor import FileEditorTool
llm = LLM(model='ollama_chat/' + sys.argv[1], base_url='http://host.docker.internal:11434', api_key='local-ollama', drop_params=True, reasoning_effort='none', enable_encrypted_reasoning=False)
agent = Agent(llm=llm, tools=[Tool(name=TerminalTool.name), Tool(name=FileEditorTool.name)])
conversation = Conversation(agent=agent, workspace='/workspace', max_iteration_per_run=30)
conversation.send_message('Implement the requirement in /workspace. If source already exists, inspect and preserve unrelated functionality. Write actual files, including tests using unittest and README. Use only Python standard library. Do not access secrets or external services. Requirement: ' + sys.argv[2])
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
SYNTAX_REPAIR = r"""
import pathlib, ast, tokenize, io
root = pathlib.Path('/workspace')
fixed = 0
for p in root.rglob('*.py'):
    if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        continue
    raw = p.read_bytes()
    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    source = raw.decode(encoding)
    try:
        ast.parse(source)
    except SyntaxError as exc:
        if exc.msg != "'(' was never closed" or not exc.lineno:
            continue
        lines = source.splitlines(keepends=True)
        i = exc.lineno - 1
        line = lines[i]
        # Only repair a single-line assertion with a missing final parenthesis.
        if not line.lstrip().startswith('self.assert') or '#' in line:
            continue
        stripped = line.rstrip('\r\n')
        lines[i] = stripped + ')' + line[len(stripped):]
        candidate = ''.join(lines)
        try:
            ast.parse(candidate)
        except SyntaxError:
            continue
        p.write_bytes(candidate.encode(encoding))
        fixed += 1
        print('Syntax repair: '+str(p.relative_to(root))+':'+str(i+1), flush=True)
raise SystemExit(0 if fixed else 1)
"""
class Requirement(BaseModel):
    requirements: str = Field(min_length=5, max_length=4000)
    model: str | None = None
    engine: str = 'auto'
    mode: str = 'local'
    repository: str = ''
    base_branch: str = 'main'
    normalize_rtf: bool = False

@router.get("/models")
def models():
    return {"default": MODEL, "models": sorted({MODEL, "llama3.2:3b", "qwen2.5-coder:7b"})}

@router.get("/engines")
def engines():
    return {"engines": ["auto", "direct", "openhands", "aider"], "aider_image": os.getenv("DISHARI_AIDER_IMAGE", "arinova-aider-worker")}

def select_engine(engine, mode):
    if engine not in engines()["engines"]:
        raise HTTPException(400, "Unsupported engine")
    if engine == "auto":
        return "openhands" if mode == "existing" else "direct"
    if engine == "direct" and mode == "existing":
        raise HTTPException(400, "Direct engine is limited to new/local projects")
    return engine

def snapshot(job):
    with LOCK:
        return {**job, "workspace_path": str(ROOT / job["id"]), "events": list(job["events"]), "elapsed_seconds": round(max(0, (job.get("finished_at") or time.time()) - job.get("started_at", time.time())), 1)}

def event(job, message, **extra):
    with LOCK:
        job["events"].append({"time": time.time(), "message": message, **extra})

def run_container(job, phase, script, args, network):
    name = "dishari-" + job["id"] + "-" + phase
    cmd = ["docker", "run", "--rm", "-i", "--name", name, "--network", network,
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "2g",
           "--pids-limit", "128", "--mount", "type=bind,source=" + str(ROOT/job["id"]) + ",target=/workspace",
           "-w", "/workspace", "--entrypoint", "python", (os.getenv("DISHARI_AIDER_IMAGE", "arinova-aider-worker") if phase == "generate" and job.get("active_engine", job.get("engine")) == "aider" else IMAGE), "-u", "-", *args]
    started = time.monotonic()
    with LOCK:
        job.update(stage=phase, live_log="", container=name)
    # Use a temporary log file rather than a pipe to avoid deadlocks.
    with tempfile.TemporaryDirectory() as logdir, open(Path(logdir)/"worker.log", "w+b") as output:
        try:
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT) as proc:
                proc.stdin.write(script.encode())
                proc.stdin.close()
                deadline = started + (900 if phase == "generate" else 90)
                while proc.poll() is None:
                    with open(output.name, "rb") as reader:
                        reader.seek(0, 2)
                        reader.seek(max(0, reader.tell()-24000))
                        tail = reader.read().decode(errors="replace")
                    with LOCK:
                        job["live_log"] = tail
                    if time.monotonic() >= deadline:
                        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
                        proc.kill()
                        proc.wait(timeout=10)
                        raise RuntimeError(phase + " timed out")
                    time.sleep(0.5)
                code = proc.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
            raise RuntimeError(phase + " timed out")
        finally:
            output.seek(0, 2)
            output.seek(max(0, output.tell()-24000))
            tail = output.read().decode(errors="replace")
            with LOCK:
                job.update(live_log=tail, container=None)
            event(job, phase + " output", output=tail, seconds=round(time.monotonic()-started, 2))
    return code

def generate(job, requirement):
    engine = job.get("active_engine", job.get("engine", "openhands"))
    script = {"direct": DIRECT, "aider": AIDER, "openhands": WORKER}[engine]
    event(job, "Starting generation engine", engine=engine, model=job["model"])
    if run_container(job, "generate", script, [job["model"], requirement], "bridge") != 0:
        raise RuntimeError(engine + " generation failed; inspect output")

def execute(job, requirement):
    try:
        evidence = {"baseline": "not_applicable", "protected_tests": "not_applicable", "validation": "pending"}
        job["harness"] = evidence
        event(job, "Harness started")
        job["stage"] = "preflight"
        evidence["preflight"] = harness.preflight(job["model"], IMAGE, job["mode"], job["engine"])
        if "failed" in evidence["preflight"].values():
            raise RuntimeError("Harness preflight failed; inspect evidence")
        event(job, "Harness preflight passed")
        if job.get("normalize_rtf"):
            from factory.rtf import normalize, generation_prompt
            event(job, "Normalizing requirement with Ollama")
            spec = normalize(requirement, job["model"])
            with LOCK:
                job["rtf"] = spec.model_dump()
            if spec.clarifications:
                event(job, "Requirement clarification required")
                with LOCK:
                    job.update(status="clarification_required", stage="clarification_required", finished_at=time.time())
                return
            requirement = generation_prompt(requirement, spec)
            event(job, "RTF schema validated")
        if job["mode"] == "existing":
            prepare_existing(job)
        before = harness.inventory(ROOT/job["id"])
        evidence["discovery"] = harness.discover(before)
        event(job, "Harness project discovery completed")
        if job["mode"] == "existing":
            evidence["baseline"] = "running"
            if run_container(job, "baseline", CHECK, [], "none") != 0:
                evidence["baseline"] = "failed"
                raise RuntimeError("Existing project baseline failed; enhancement blocked")
            evidence["baseline"] = "passed"
            event(job, "Harness baseline passed; original tests protected")
        from langgraph.graph import StateGraph, START, END
        from typing import TypedDict

        class State(TypedDict):
            attempt: int
            feedback: str
            passed: bool

        def generation(state: State):
            prompt = requirement
            if state["feedback"]:
                prompt += "\nFix these evaluation failures:\n" + state["feedback"]
            if state["feedback"] and job.get("engine") == "direct":
                if "was never closed" in state["feedback"]:
                    event(job, "Trying deterministic syntax repair")
                    if run_container(job, "syntax-repair", SYNTAX_REPAIR, [], "none") == 0:
                        return {}
                prompt += "\nRepair only the affected files. Preserve existing tests and unrelated code. Do not regenerate the entire project."
            if state["feedback"] and job.get("engine") == "direct":
                previous = job.get("active_engine", "direct")
                candidates = ["aider", "openhands"] if previous == "direct" else ["openhands"] if previous == "aider" else []
                for candidate in candidates:
                    image = os.getenv("DISHARI_AIDER_IMAGE", "arinova-aider-worker") if candidate == "aider" else IMAGE
                    probe = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=20)
                    if probe.returncode:
                        event(job, "Fallback engine unavailable", engine=candidate, image=image)
                        continue
                    with LOCK:
                        job["active_engine"] = candidate
                    event(job, "Switching repair engine", previous=previous, engine=candidate, attempt=state["attempt"])
                    break
                else:
                    event(job, "No further fallback engine available", engine=previous)
            try:
                generate(job, prompt)
            except RuntimeError as exc:
                event(job, "Generation engine failed", engine=job.get("active_engine", job.get("engine", "openhands")), error=str(exc))
                if job.get("engine") != "direct":
                    raise
                previous = job.get("active_engine", "direct")
                candidates = ["aider", "openhands"] if previous == "direct" else ["openhands"] if previous == "aider" else []
                for candidate in candidates:
                    image = os.getenv("DISHARI_AIDER_IMAGE", "arinova-aider-worker") if candidate == "aider" else IMAGE
                    probe = subprocess.run(["docker", "image", "inspect", image], capture_output=True, timeout=20)
                    if probe.returncode:
                        event(job, "Fallback engine unavailable", engine=candidate, image=image)
                        continue
                    with LOCK:
                        job["active_engine"] = candidate
                    event(job, "Switching generation engine", previous=previous, engine=candidate, reason="generation failure")
                    try:
                        generate(job, prompt)
                        break
                    except RuntimeError as failure:
                        event(job, "Generation engine failed", engine=candidate, error=str(failure))
                        previous = candidate
                else:
                    raise RuntimeError("Generation failed; available fallback engines exhausted") from exc
            return {}

        def evaluation(state: State):
            if job["mode"] == "existing":
                harness.protect(before, harness.inventory(ROOT/job["id"]), evidence["discovery"]["test_files"])
                evidence["protected_tests"] = "unchanged"
            if job["mode"] == "existing":
                delta = harness.changes(before, harness.inventory(ROOT/job["id"]))
                evidence["changes"] = delta
                source_changes = [n for n in delta["added"] + delta["modified"] if n.endswith(".py") and not n.rsplit("/",1)[-1].startswith("test")]
                if not source_changes:
                    evidence["validation"] = "failed"
                    evidence["evaluation_attempts"] = state["attempt"] + 1
                    feedback = "No implementation source changes detected. Edit actual Python implementation files and add separate tests; do not merely describe changes."
                    event(job, "No-op enhancement blocked", error=feedback)
                    if state["attempt"] >= 2:
                        raise RuntimeError(feedback)
                    return {"passed": False, "attempt": state["attempt"]+1, "feedback": feedback}
            passed = run_container(job, "evaluate", CHECK, [], "none") == 0
            evidence["validation"] = "passed" if passed else "failed"
            evidence["evaluation_attempts"] = state["attempt"] + 1
            if not passed and state["attempt"] >= (3 if job.get("engine") == "direct" else 2):
                raise RuntimeError("Compilation or unit tests failed after bounded repair attempts")
            if not passed:
                event(job, "Repairing failed evaluation", attempt=state["attempt"]+1)
            feedback = next((e.get("output", "") for e in reversed(job["events"]) if e.get("message") == "evaluate output"), "")[-6000:]
            if not passed and state["feedback"] and feedback == state["feedback"]:
                event(job, "Repeated evaluation error detected")
            return {"passed": passed, "attempt": state["attempt"]+1, "feedback": feedback}

        graph = StateGraph(State)
        graph.add_node("generate", generation)
        graph.add_node("evaluate", evaluation)
        graph.add_edge(START, "generate")
        graph.add_edge("generate", "evaluate")
        graph.add_conditional_edges("evaluate", lambda state: END if state["passed"] else "generate", {END: END, "generate": "generate"})
        graph.compile().invoke({"attempt": 0, "feedback": "", "passed": False})
        after = harness.inventory(ROOT/job["id"])
        evidence["changes"] = harness.protect(before, after, evidence["discovery"]["test_files"]) if job["mode"] == "existing" else harness.changes(before, after)
        event(job, "Harness change evidence recorded")
        job["digest"] = source_digest(ROOT/job["id"])
        event(job, "Compilation and generated unit tests passed")
        with LOCK:
            job.update(status="passed", stage="passed", finished_at=time.time())
    except Exception as exc:
        job.setdefault("harness", {})["failure_category"] = harness.classify(str(exc))
        event(job, "Failed", error=str(exc))
        with LOCK:
            job.update(status="failed", stage="failed", finished_at=time.time())

@router.post("/jobs", status_code=202)
def start(req: Requirement):
    validate_target(req)
    engine = select_engine(req.engine, req.mode)
    selected = req.model or MODEL
    if selected not in models()["models"]:
        raise HTTPException(400, "Unsupported local model")
    with LOCK:
        if any(j["status"] in {"running", "delivering"} for j in JOBS.values()):
            raise HTTPException(409, "One local job at a time")
        ident = uuid.uuid4().hex
        (ROOT/ident).mkdir(parents=True)
        job = {"id": ident, "status": "running", "stage": "queued", "started_at": time.time(), "live_log": "", "model": selected, "engine": engine, "events": [], "mode": req.mode, "repository": req.repository, "base_branch": req.base_branch, "normalize_rtf": req.normalize_rtf}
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
        if any(part.startswith(".") for part in p.relative_to(ROOT/ident).parts) or p.is_symlink() or not p.is_file() or p.suffix not in {".py", ".md", ".txt", ".json", ".toml"}:
            continue
        if not p.resolve().is_relative_to(ROOT/ident):
            continue
        try:
            with p.open("rb") as f:
                files[str(p.relative_to(ROOT/ident))] = f.read(32000).decode(errors="replace")
        except OSError:
            continue
    result["files"] = files
    result["file_count"] = len(files)
    return result


# Internal GitHub delivery. Git metadata and credentials stay outside agent workspace.
def validate_target(req):
    if req.mode not in {"local", "new", "existing"}:
        raise HTTPException(400, "Invalid mode")
    if req.mode == "local":
        return
    owner = os.getenv("DISHARI_GITHUB_OWNER", "")
    if not owner or not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        raise HTTPException(400, "Configure DISHARI_GITHUB_OWNER first")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", req.repository):
        raise HTTPException(400, "Enter repository name only")
    if req.repository.lower() == "arinova-ai-engineer-lab":
        raise HTTPException(400, "Factory repository cannot be a delivery target")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,100}", req.base_branch) or ".." in req.base_branch:
        raise HTTPException(400, "Invalid base branch")

def command(args, cwd=None):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout)[-3000:])
    return result.stdout.strip()

def remote(job):
    return os.environ["DISHARI_GITHUB_OWNER"] + "/" + job["repository"]

def checkout_dir(job):
    return ROOT / ("git-" + job["id"])

def prepare_existing(job):
    event(job, "Cloning approved internal repository")
    dest = checkout_dir(job)
    command(["gh", "repo", "clone", remote(job), str(dest), "--", "--branch", job["base_branch"], "--single-branch"])
    job["base_sha"] = command(["git", "rev-parse", "HEAD"], dest)
    for p in dest.iterdir():
        if p.name != ".git":
            if p.is_symlink():
                raise RuntimeError("Symlink repositories are unsupported")
            if p.is_dir():
                shutil.copytree(p, ROOT/job["id"]/p.name, symlinks=True)
            else:
                shutil.copy2(p, ROOT/job["id"]/p.name)

def source_files(root):
    allowed = {".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".cfg", ".ini"}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(x.startswith(".") or x == "__pycache__" for x in rel.parts):
            continue
        if p.is_symlink():
            raise RuntimeError("Symlink output is unsupported")
        if p.is_file() and p.suffix.lower() in allowed:
            if p.stat().st_size > 1_000_000:
                raise RuntimeError("Source file exceeds demo limit")
            yield rel, p

def source_digest(root):
    h = hashlib.sha256()
    for rel, p in source_files(root):
        h.update(str(rel).encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()

class Delivery(BaseModel):
    approve: bool = False
    repository: str = ''

@router.post("/jobs/{ident}/deliver")
def deliver(ident: str, req: Delivery):
    with LOCK:
        job = JOBS.get(ident)
        if not job:
            raise HTTPException(404, "Unknown job")
        if not req.approve or job["status"] != "passed":
            raise HTTPException(409, "Passing evaluation and explicit approval required")
        if job["mode"] == "local":
            validate_target(Requirement(requirements="Publish reviewed source", mode="new", repository=req.repository))
            job.update(mode="new", repository=req.repository)
        job["status"] = "delivering"
    try:
        src = ROOT/ident
        if source_digest(src) != job["digest"]:
            raise RuntimeError("Source changed after evaluation")
        dest = checkout_dir(job)
        target = remote(job)
        branch = "factory/" + ident[:12]
        if job["mode"] == "new":
            command(["gh", "repo", "create", target, "--private"])
            dest.mkdir()
            command(["git", "init", "-b", "main"], dest)
            command(["git", "remote", "add", "origin", "https://github.com/" + target + ".git"], dest)
            branch = "main"
        else:
            command(["git", "checkout", "-b", branch], dest)
        # Copy only reviewed source types. Existing deletions are deliberately unsupported.
        for rel, p in source_files(src):
            out = dest/rel
            if not out.resolve().is_relative_to(dest.resolve()):
                raise RuntimeError("Unsafe destination")
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)
            command(["git", "add", "--", str(rel)], dest)
        command(["git", "commit", "-m", "Dishari Nova approved engineering job " + ident], dest)
        command(["git", "push", "-u", "origin", branch], dest)
        sha = command(["git", "rev-parse", "HEAD"], dest)
        event(job, "Git push completed", repository=target, branch=branch, commit=sha)
        with LOCK:
            job["status"] = "delivered"
            job["delivery"] = {"repository": target, "branch": branch, "commit": sha,
                               "url": "https://github.com/" + target + "/tree/" + branch}
    except Exception as exc:
        event(job, "Delivery failed; inspect remote and local checkout before retry", error=str(exc))
        with LOCK:
            job["status"] = "delivery_failed"
        raise HTTPException(502, "Delivery failed; inspect job events") from exc
    return snapshot(job)
