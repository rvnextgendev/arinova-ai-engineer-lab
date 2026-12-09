from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from factory.skill_intelligence import CATALOG, plan, export_skill

router = APIRouter(prefix="/api/skill-intelligence", tags=["skill-intelligence"])

class Requirement(BaseModel):
    requirement: str = Field(min_length=1, max_length=10000)

@router.get("/catalog")
def catalog():
    return [s.manifest() for s in CATALOG]

@router.post("/plan")
def build_plan(body: Requirement):
    return {"mode": "planning-only", "skills": plan(body.requirement)}

@router.get("/skills/{name}/SKILL.md", response_class=PlainTextResponse)
def skill(name: str):
    try:
        return export_skill(name)
    except KeyError:
        raise HTTPException(404, "Unknown skill")
