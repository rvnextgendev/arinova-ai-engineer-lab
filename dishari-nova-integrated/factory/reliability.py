"""Local operator reliability and usage foundation. No prompt or credential storage."""
import os, sqlite3, time, shutil, json, urllib.request
from pathlib import Path
from contextlib import closing
from fastapi import APIRouter
router = APIRouter(prefix="/api/reliability")

def connect():
    path = Path(os.getenv("DISHARI_RELIABILITY_DB", str(Path.home()/".dishari-nova"/"reliability.db")))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS usage (at REAL, stage TEXT, model TEXT, input_tokens INTEGER, output_tokens INTEGER, seconds REAL, success INTEGER)")
    return db

def record_usage(stage, model, response, seconds, success=True):
    with closing(connect()) as db, db:
        db.execute("INSERT INTO usage VALUES (?,?,?,?,?,?,?)", (time.time(), stage, model, response.get("prompt_eval_count"), response.get("eval_count"), seconds, int(success)))

def ollama_json(path, payload, stage, timeout=90):
    start = time.monotonic()
    result = {}
    success = False
    try:
        req = urllib.request.Request(os.getenv("OLLAMA_URL","http://localhost:11434").rstrip("/") + path, data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            result = json.load(response)
        success = True
        return result
    finally:
        from factory.cost_intelligence import record_ollama
        elapsed = time.monotonic()-start
        record_ollama(payload.get("model","unknown"), stage, result, elapsed*1000,
                      "success" if success else "failed", embedding=path == "/api/embed")
        try:
            record_usage(stage, payload.get("model","unknown"), result, elapsed, success)
        except Exception:
            # Legacy endpoint remains available; telemetry must not mask inference errors.
            pass

@router.get("/health")
def health():
    checks = {"docker_cli": bool(shutil.which("docker")), "git_cli": bool(shutil.which("git")), "github_cli": bool(shutil.which("gh")), "github_owner_configured": bool(os.getenv("DISHARI_GITHUB_OWNER")), "rag_dsn_configured": bool(os.getenv("DISHARI_RAG_DSN"))}
    try:
        with urllib.request.urlopen(os.getenv("OLLAMA_URL","http://localhost:11434").rstrip("/")+"/api/tags", timeout=3) as response:
            models = [m["name"] for m in json.load(response).get("models",[])]
        checks["ollama_reachable"] = True
    except Exception:
        models = []
        checks["ollama_reachable"] = False
    return {"checks": checks, "models": models, "scope":"local operator; CLI presence is not service readiness"}

@router.get("/usage")
def usage():
    with closing(connect()) as db:
        rows = db.execute("SELECT stage,model,count(*),sum(input_tokens),sum(output_tokens),sum(seconds),sum(success),count(input_tokens),count(output_tokens) FROM usage GROUP BY stage,model").fetchall()
    keys = ["stage","model","calls","input_tokens","output_tokens","seconds","successful_calls","known_input_counts","known_output_counts"]
    return {"groups":[dict(zip(keys,row)) for row in rows], "provider":"ollama", "api_cost_usd":0, "compute_cost_usd":None, "scope":"instrumented host calls only; worker calls not included"}
