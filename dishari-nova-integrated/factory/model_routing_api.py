"""Administrator-only routing policy configuration, dry-run and actual evidence."""
import re
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from . import model_routing as routing
from .observability_api import auth, role_identity

router = APIRouter()


def authorize(request, write=False):
    auth(request)
    user = role_identity(request)
    if user and user["role"] != "admin":
        raise HTTPException(403, "Admin routing access required")
    if write and (request.headers.get("origin") != str(request.base_url).rstrip("/")
                  or request.headers.get("X-Model-Routing") != "1"):
        raise HTTPException(403, "Same-origin routing request required")
    return user["username"] if user else "local-review"


@router.get("/model-routing", response_class=HTMLResponse)
def page(request: Request):
    authorize(request)
    return (Path(__file__).resolve().parents[1]/"docs"/"model_routing.html").read_text(encoding="utf-8")


@router.get("/api/model-routing/policy")
def policy(request: Request):
    authorize(request)
    version, data = routing.current()
    return JSONResponse({"version":version,"policy":data.model_dump(),"history":routing.versions()},headers={"Cache-Control":"no-store"})


@router.get("/api/model-routing/policy/{version}")
def old_policy(version: int, request: Request):
    authorize(request)
    try:
        return {"version": version, "policy": routing.versioned(version).model_dump()}
    except ValueError as exc:
        raise HTTPException(404,str(exc)) from exc


class Save(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    expected_version: int = Field(ge=0)
    policy: routing.Policy


@router.post("/api/model-routing/policy")
def update(body: Save, request: Request):
    actor = authorize(request, True)
    try:
        version = routing.save(body.expected_version,body.policy,actor)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc
    return {"version":version,"policy":body.policy.model_dump(),"history":routing.versions()}


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    requirement: str = Field(min_length=5,max_length=4000)
    policy: routing.Policy
    fallback: bool = True


@router.post("/api/model-routing/preview")
def preview(body: Preview, request: Request):
    authorize(request, True)
    try:
        available = routing.installed_models()
    except Exception as exc:
        raise HTTPException(503,"Ollama discovery unavailable; restart Ollama") from exc
    try:
        route = routing.plan(body.requirement,body.policy,available,None,body.fallback)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc
    return {"simulation":True,"installed":available,"route":route,"policy_enabled":body.policy.enabled}


@router.get("/api/model-routing/jobs/{ident}")
def job_evidence(ident: str, request: Request):
    authorize(request)
    if not re.fullmatch(r"[a-f0-9]{32}",ident):
        raise HTTPException(400,"Invalid job ID")
    from . import codegen
    with codegen.LOCK:
        live = codegen.JOBS.get(ident)
    data = codegen.snapshot(live) if live else codegen.archived(ident)
    if not data:
        raise HTTPException(404,"Unknown job")
    return {"id":ident,"model":data.get("model"),"status":data.get("status"),
            "archived":bool(data.get("archived")),"route":data.get("model_route"),
            "switches":data.get("model_switches",0),
            "events":[e for e in data.get("events",[]) if e.get("model_routing") is True]}
