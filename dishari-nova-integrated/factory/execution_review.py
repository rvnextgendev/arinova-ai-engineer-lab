import os, json, re
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from .review import authorize
from . import codegen
from .rtf import draft_timeout_seconds

router = APIRouter(prefix="/api/execution-review")
FLAGS = {"approval":"DISHARI_REQUIRE_APPROVAL","checkpoints":"DISHARI_CHECKPOINTS","mcp":"DISHARI_MCP_AUTO","learning_capture":"DISHARI_LEARNING_CAPTURE","learning":"DISHARI_LEARNING_V06"}

class Settings(BaseModel):
    approval: bool
    checkpoints: bool
    mcp: bool
    learning_capture: bool
    learning: bool
    rtf_timeout: int = Field(ge=10,le=600)
    direct_profile: Literal["compact","balanced","extended"] | None = None

def settings():
    profile=os.getenv("DISHARI_DIRECT_PROFILE","balanced")
    if profile not in codegen.DIRECT_PROFILES:
        profile="balanced"
    return {**{k:os.getenv(v)=="1" for k,v in FLAGS.items()},"rtf_timeout":draft_timeout_seconds(),
            "direct_profile":profile,"direct_profiles":codegen.DIRECT_PROFILES}

@router.get("/settings")
def get_settings(request: Request):
    authorize(request)
    return settings()

@router.post("/settings")
def set_settings(body: Settings, request: Request):
    authorize(request)
    if request.headers.get("origin") != str(request.base_url).rstrip("/") or request.headers.get("X-Execution-Review") != "1":
        raise HTTPException(403,"Same-origin review required")
    with codegen.LOCK:
        if any(j["status"] in {"running","delivering"} for j in codegen.JOBS.values()):
            raise HTTPException(409,"Wait for active job to finish")
        for key,env in FLAGS.items():
            os.environ[env]="1" if getattr(body,key) else "0"
        os.environ["DISHARI_RTF_TIMEOUT"]=str(body.rtf_timeout)
        if body.direct_profile is not None:
            os.environ["DISHARI_DIRECT_PROFILE"]=body.direct_profile
    return settings()

@router.get("/checkpoints/{ident}")
def checkpoints(ident: str, request: Request):
    authorize(request)
    if not re.fullmatch("[a-f0-9]{32}",ident):
        raise HTTPException(400,"Invalid job ID")
    root=codegen.ROOT/"checkpoints"/ident
    records=[]
    for p in sorted(root.glob("*/manifest.json"))[:100]:
        if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
            continue
        records.append(json.loads(p.read_text(encoding="utf-8")))
    return sorted(records,key=lambda x:x["at"])
