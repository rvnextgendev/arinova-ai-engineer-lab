"""Local-only demo controls; uses the real issue polling pipeline."""
import os, json, re, threading
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from pathlib import Path
from factory import github_autonomy as ga, codegen

router = APIRouter()
lock = threading.Lock()

class Setup(BaseModel):
    owner: str = Field(default="", max_length=39)
    inbox: str = "engineering-inbox"
    target: str = "calculator-demo"
    branch: str = "main"
    engine: str = "auto"
    model: str = ""
    fallback: bool = True
    timeout_seconds: int = Field(default=600,ge=60,le=900)
    max_engine_attempts: int = Field(default=4,ge=1,le=8)

class Ticket(BaseModel):
    title: str = Field(min_length=5,max_length=150)
    body: str = Field(min_length=5,max_length=3400)
    mode: str = "new"
    stack: str = "python"
    backlog_only: bool = False

def local(request):
    if not request.client or request.client.host not in {"127.0.0.1","::1"}:
        raise HTTPException(403,"Local demo only")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403,"Cross-site request rejected")

def call(args):
    try:
        return ga.gh(args).strip()
    except Exception as exc:
        raise HTTPException(502,"GitHub command failed: "+type(exc).__name__) from exc

@router.get("/demo/github",response_class=HTMLResponse)
def page(request: Request):
    local(request)
    return (Path(__file__).parent.parent/"docs"/"github_demo.html").read_text(encoding="utf-8")

@router.post("/api/demo/setup")
def setup(data: Setup, request: Request):
    local(request)
    owner=(data.owner.strip() or os.getenv("DISHARI_GITHUB_OWNER","")).strip()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?",owner):
        raise HTTPException(400,"Enter a valid GitHub username or organization in GitHub owner")
    for name in (data.inbox,data.target):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}",name) or name.lower()=="arinova-ai-engineer-lab":
            raise HTTPException(400,"Invalid demo repository")
    if data.inbox.lower()==data.target.lower():
        raise HTTPException(400,"Inbox and target must differ")
    # Owner-dependent target validation is performed under the setup lock.
    for mode in ("new","existing"):
        codegen.select_engine(data.engine,mode)
    if data.model and data.model not in codegen.models()["models"]:
        raise HTTPException(400,"Unsupported model")
    with lock:
        if ga.worker and ga.worker.is_alive():
            raise HTTPException(409,"Worker already configured; restart to change settings")
        call(["auth","status"])
        previous_owner = os.environ.get("DISHARI_GITHUB_OWNER")
        os.environ["DISHARI_GITHUB_OWNER"] = owner
        try:
            codegen.validate_target(codegen.Requirement(requirements="Demo setup",mode="existing",repository=data.target,base_branch=data.branch))
        finally:
            if previous_owner is None:
                os.environ.pop("DISHARI_GITHUB_OWNER", None)
            else:
                os.environ["DISHARI_GITHUB_OWNER"] = previous_owner
        full=owner+"/"+data.inbox
        try:
            ga.gh(["repo","view",full,"--json","name"])
        except Exception:
            call(["repo","create",full,"--private","--add-readme"])
        for label in ("dishari-ready","dishari-target:new","dishari-target:existing"):
            call(["label","create",label,"--repo",full,"--force","--color","1D76DB"])
        os.environ["DISHARI_GITHUB_OWNER"]=owner
        os.environ["DISHARI_ISSUE_REPO"]=data.inbox
        os.environ["DISHARI_ISSUE_TARGETS"]=json.dumps({m:{"mode":m,"repository":data.target,"base_branch":data.branch,"stack":"python","engine":data.engine,"model":data.model or None,"fallback":data.fallback,"timeout_seconds":data.timeout_seconds,"max_engine_attempts":data.max_engine_attempts} for m in ("new","existing")})
        os.environ["DISHARI_GITHUB_AUTO"]="1"
        ga.startup()
    return {"inbox":full,"target":owner+"/"+data.target,"enabled":True}

@router.post("/api/demo/ticket")
def ticket(data: Ticket, request: Request):
    local(request)
    if data.mode not in {"new","existing"}:
        raise HTTPException(400,"Invalid mode")
    if not ga.worker or not ga.worker.is_alive():
        raise HTTPException(409,"Set up demo first")
    owner,source,targets=ga.config()
    if data.stack not in {"python","angular","dotnet","fullstack","other"}:
        raise HTTPException(400,"Unsupported technology selection")
    backlog = data.backlog_only or data.stack != "python"
    technology = {"python":"Python","angular":"Angular","dotnet":".NET (dotnet / C#)","fullstack":"Angular + .NET + SQL","other":"Other / as specified"}[data.stack]
    body = "## Technology\n"+technology+"\n\n## Scenario\n"+data.mode+"\n\n"+data.body
    args=["issue","create","--repo",owner+"/"+source,"--title",data.title,"--body",body]
    if not backlog:
        args += ["--label",ga.LABEL,"--label","dishari-target:"+data.mode]
    return {"url":call(args),"stack":data.stack,"backlog_only":backlog,"execution_queued":not backlog}

@router.get("/api/demo/health")
def health(request: Request):
    local(request)
    import subprocess
    from factory import engine_policy
    def probe(args):
        try:
            return subprocess.run(args,capture_output=True,timeout=5).returncode == 0
        except (OSError,subprocess.TimeoutExpired):
            return False
    return {"api":"ready","github_owner":os.getenv("DISHARI_GITHUB_OWNER",""),"github_authenticated":probe(["gh","auth","status"]),"docker":probe(["docker","info"]),
            "engines":{e:probe(["docker","image","inspect",engine_policy.image(e,codegen.IMAGE)]) for e in engine_policy.ENGINES},
            "listener":bool(ga.worker and ga.worker.is_alive()),
            "active_jobs":sum(j["status"] in {"running","delivering"} for j in list(codegen.JOBS.values()))}

@router.post("/api/demo/cancel/{ident}")
def cancel(ident: str, request: Request):
    local(request)
    with codegen.LOCK:
        job=codegen.JOBS.get(ident)
        if not job or job["status"]!="running":
            raise HTTPException(409,"No running job")
        job["cancel_requested"]=True
    return {"status":"cancellation_requested"}
