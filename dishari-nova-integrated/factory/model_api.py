from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from .review import authorize
from .model_intelligence import installed_models, choose_model, probe
import os

router = APIRouter()

@router.get("/api/model-intelligence")
def registry(request: Request):
    authorize(request)
    try:
        available = installed_models()
    except Exception as exc:
        raise HTTPException(503, "Ollama discovery unavailable") from exc
    preferred = os.getenv("DISHARI_CODEGEN_MODEL", "llama3.2:3b")
    try:
        selected = choose_model(preferred, available)
    except ValueError:
        selected = None
    return {"installed": available, "preferred": preferred, "automatic_candidate": selected}

class Probe(BaseModel):
    model: str = Field(min_length=1, max_length=200)

@router.post("/api/model-intelligence/probe")
def diagnostic(body: Probe, request: Request):
    authorize(request)
    if request.headers.get("origin") != str(request.base_url).rstrip("/") or request.headers.get("X-Model-Probe") != "1":
        raise HTTPException(403, "Same-origin diagnostic required")
    try:
        return probe(body.model)
    except Exception as exc:
        raise HTTPException(503, "Model diagnostic failed") from exc
