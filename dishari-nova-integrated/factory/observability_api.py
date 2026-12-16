"""Local operator observability UI and read-only job cost lookup."""
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from . import cost_intelligence as costs
from .review import authorize
from .observability_export import status as export_status

router = APIRouter()
ROOT = Path(__file__).resolve().parents[1]


def auth(request, mutate=False):
    authorize(request)
    if request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(403, "Local Studio only")
    if mutate and (request.headers.get("origin") != str(request.base_url).rstrip("/")
                   or request.headers.get("X-Nova-Observability") != "1"):
        raise HTTPException(403, "Same-origin Studio mutation required")


def no_store(data):
    return JSONResponse(data, headers={"Cache-Control":"no-store"})


@router.get("/observability-intelligence", response_class=HTMLResponse)
def page(request: Request):
    auth(request)
    return HTMLResponse((ROOT/"docs"/"Observability_Intelligence.html").read_text(encoding="utf-8"),
                        headers={"Cache-Control":"no-store"})


@router.get("/api/cost-intelligence/summary")
def summary(request: Request):
    auth(request)
    from .telemetry import db, metrics_summary
    with closing(db()) as c:
        c.row_factory = __import__("sqlite3").Row
        events = [dict(r) for r in c.execute("""SELECT kind,name,status,COUNT(*) count,AVG(ms) mean_ms
            FROM events WHERE kind IN ('request','engine_attempt','phase','codegen','evaluation','test')
            AND status!='START' GROUP BY kind,name,status ORDER BY kind,name,status""")]
    return no_store({**costs.summary(), "events":events, "quality":metrics_summary(),
                     "export":export_status(), "pricing":costs.pricing()})


@router.get("/api/cost-intelligence/jobs/{ident}")
def job(ident: str, request: Request):
    auth(request)
    if not costs.identifier(ident):
        raise HTTPException(404,"Unknown job")
    from .codegen import JOBS, archived
    record = JOBS.get(ident) or archived(ident)
    if not record:
        raise HTTPException(404,"Unknown job")
    return no_store(costs.job_summary(ident, record.get("approval_id")))


class Rate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(min_length=1,max_length=200)
    model: str = Field(min_length=1,max_length=200)
    input_rate: Decimal = Field(ge=0,le=100000)
    output_rate: Decimal = Field(ge=0,le=100000)


@router.post("/api/cost-intelligence/pricing")
def pricing(body: Rate, request: Request):
    auth(request, True)
    try:
        costs.set_price(body.provider,body.model,body.input_rate,body.output_rate)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    return no_store({"pricing":costs.pricing(),"scope":"Future usage only; historical rates unchanged"})


class Budget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monthly_usd: Decimal = Field(gt=0,le=10000000)


@router.post("/api/cost-intelligence/budget")
def budget(body: Budget, request: Request):
    auth(request, True)
    costs.set_budget(body.monthly_usd)
    return no_store({"budget":costs.summary()["budget"]})


def command_state(args):
    if not shutil.which(args[0]):
        return "cli_missing"
    try:
        result = subprocess.run(args,capture_output=True,timeout=5)
        return "ready" if result.returncode == 0 else "unavailable"
    except (OSError,subprocess.SubprocessError):
        return "unavailable"


def infrastructure():
    from .control import health, probe
    from .model_intelligence import installed_models
    from .codegen import IMAGE
    from .engine_policy import image
    from .orchestration import capabilities
    checks = {
        "docker_daemon":lambda:command_state(["docker","version","--format","{{.Server.Version}}"]),
        "github_auth":lambda:command_state(["gh","auth","status"]),
        "git":lambda:command_state(["git","--version"]),
        "grafana":lambda:probe("http://127.0.0.1:3001/api/health"),
        "prometheus":lambda:probe("http://127.0.0.1:9090/-/ready"),
        "pushgateway":lambda:probe("http://127.0.0.1:9091/-/ready"),
        "alloy":lambda:probe("http://127.0.0.1:12345/-/ready"),
        "loki":lambda:probe("http://127.0.0.1:3100/ready"),
        "tempo":lambda:probe("http://127.0.0.1:3200/ready"),
        **{f"worker_{engine}":lambda engine=engine:command_state(["docker","image","inspect",image(engine, IMAGE)])
            for engine in ("direct","aider","openhands","opencode")}
    }
    with ThreadPoolExecutor(max_workers=8) as pool:
        tasks={key:pool.submit(fn) for key,fn in checks.items()}
        official=pool.submit(health)
        models=pool.submit(installed_models)
        result={key:task.result() for key,task in tasks.items()}
        result.update(official.result())
        try:
            result["ollama"]="ready"
            local_models=models.result()
        except Exception:
            local_models=[]
            result["ollama"]="unavailable"
    disk=shutil.disk_usage(ROOT)
    return {"checked_at":time.time(), "checks":result, "installed_models":local_models,
            "configuration":{"github_owner":bool(os.getenv("DISHARI_GITHUB_OWNER")),
                             "rag_postgres_dsn":bool(os.getenv("DISHARI_RAG_DSN")),
                             "mcp_auto":capabilities()["mcp_auto"],
                             "github_autonomy":os.getenv("DISHARI_GITHUB_AUTO")=="1"},
            "host":{"logical_cpu_count":os.cpu_count(),"disk_free_bytes":disk.free,"disk_total_bytes":disk.total},
            "scope":"Local read-only checks, CLI exit codes and HTTP reachability. Configuration is not integration readiness. Jira/Azure DevOps deployment flows remain simulations."}


@router.get("/api/cost-intelligence/health")
def health(request: Request):
    auth(request)
    snapshot = infrastructure()
    try:
        from .telemetry import emit
        for name, state in snapshot["checks"].items():
            emit("health", name, state)
    except Exception:
        pass
    return no_store(snapshot)
