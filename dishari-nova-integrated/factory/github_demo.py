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
    inbox: str = "engineering-inbox"
    target: str = "calculator-demo"
    branch: str = "main"

class Ticket(BaseModel):
    title: str = Field(min_length=5,max_length=150)
    body: str = Field(min_length=5,max_length=3400)
    mode: str = "new"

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
    owner=os.getenv("DISHARI_GITHUB_OWNER","")
    if not re.fullmatch(r"[A-Za-z0-9-]+",owner):
        raise HTTPException(400,"Configure GitHub owner using configure.ps1 first")
    for name in (data.inbox,data.target):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}",name) or name.lower()=="arinova-ai-engineer-lab":
            raise HTTPException(400,"Invalid demo repository")
    if data.inbox.lower()==data.target.lower():
        raise HTTPException(400,"Inbox and target must differ")
    codegen.validate_target(codegen.Requirement(requirements="Demo setup",mode="existing",repository=data.target,base_branch=data.branch))
    with lock:
        if ga.worker and ga.worker.is_alive():
            raise HTTPException(409,"Worker already configured; restart to change settings")
        call(["auth","status"])
        full=owner+"/"+data.inbox
        try:
            ga.gh(["repo","view",full,"--json","name"])
        except Exception:
            call(["repo","create",full,"--private","--add-readme"])
        for label in ("dishari-ready","dishari-target:new","dishari-target:existing"):
            call(["label","create",label,"--repo",full,"--force","--color","1D76DB"])
        os.environ["DISHARI_ISSUE_REPO"]=data.inbox
        os.environ["DISHARI_ISSUE_TARGETS"]=json.dumps({m:{"mode":m,"repository":data.target,"base_branch":data.branch,"stack":"python"} for m in ("new","existing")})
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
    return {"url":call(["issue","create","--repo",owner+"/"+source,"--title",data.title,"--body",data.body,"--label",ga.LABEL,"--label","dishari-target:"+data.mode])}
