"""Local, read-only enterprise capability planning. Not an authorization boundary."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
def model_names():
    from factory.app import MODELS
    return sorted(MODELS)

router = APIRouter(prefix="/api/enterprise")
CATALOG = {
    "source_control": {"native_git": "planned", "github": "planned", "azure_devops": "planned", "gitlab": "planned", "mcp": "planned"},
    "application_rag": {"disabled": "not_required", "arinova": "local_demo", "customer_api": "planned", "customer_mcp": "planned"},
    "execution": {"local": "local_demo", "customer_runner": "planned", "customer_hosted": "planned"},
}
PROFILES = {
    "internal": {"source_control": "github", "application_rag": "arinova", "execution": "local", "factory_llm": "extractive"},
    "customer_a": {"source_control": "azure_devops", "application_rag": "customer_api", "execution": "customer_runner", "factory_llm": "ollama"},
    "customer_b": {"source_control": "gitlab", "application_rag": "customer_mcp", "execution": "customer_hosted", "factory_llm": "extractive"},
}

class Plan(BaseModel):
    tenant: str
    application_type: str = "ai"
    overrides: dict[str, str] = {}

def resolve_plan(request: Plan):
    if request.tenant not in PROFILES or request.application_type not in {"ai", "traditional"}:
        raise ValueError("Unknown demo profile or application type")
    selected = {**PROFILES[request.tenant], **request.overrides}
    catalog = {**CATALOG, "factory_llm": {n: "registered" for n in model_names()}}
    if request.application_type == "traditional":
        selected["application_rag"] = "disabled"
    for key, value in selected.items():
        if key not in catalog or value not in catalog[key]:
            raise ValueError("Unknown or disabled capability selection")
    statuses = {key: catalog[key][value] for key, value in selected.items()}
    return {"tenant": request.tenant, "application_type": request.application_type,
            "providers": selected, "statuses": statuses,
            "blockers": [key for key, status in statuses.items() if status == "planned"],
            "execution_authorized": False, "mode": "planning_only"}

@router.get("/catalog")
def catalog():
    return {"capabilities": CATALOG, "profiles": PROFILES, "factory_llm": model_names()}

@router.post("/resolve")
def resolve(request: Plan):
    try:
        return resolve_plan(request)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
