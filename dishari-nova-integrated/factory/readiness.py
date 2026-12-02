"""Evidence-aware sprint tracker and last local validation report."""
import json
from pathlib import Path
from fastapi import APIRouter
router = APIRouter(prefix="/api/readiness")
ROOT = Path(__file__).resolve().parents[1]

@router.get("")
def readiness():
    report = None
    try:
        report = json.loads((ROOT/"logs/validation.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        pass
    return {"sprint1": {"provider_registry":"implemented","service_health":"implemented","management":"implemented","validation":"see last local report","sqlite_security":"requires dependency audit"},
            "sprint2":{"application_dna":"implemented; bounded tracked source","dependency_map":"Python imports and .NET project/package references","impact":"heuristic direct hints only"},
            "last_validation":report,"release_ready":False,"note":"Local report is historical, not proof of current commit or production readiness."}
