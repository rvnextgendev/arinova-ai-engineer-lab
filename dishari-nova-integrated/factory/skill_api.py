from fastapi import APIRouter, HTTPException, Request
from factory.telemetry import emit, read
from factory.review import authorize
import uuid, time, os
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from factory.skill_intelligence import discover, plan, export_skill

router = APIRouter(prefix="/api/skill-intelligence", tags=["skill-intelligence"])

class Requirement(BaseModel):
    requirement: str = Field(min_length=1, max_length=10000)

@router.get("/catalog")
def catalog():
    return [s.manifest() for s in discover()]

@router.post("/plan")
def build_plan(body: Requirement):
    start = time.monotonic()
    selected = plan(body.requirement)
    run_id = uuid.uuid4().hex
    if os.getenv("DISHARI_REVIEW_MODE") == "1":
        emit("skill-routing", "plan", "selected", (time.monotonic()-start)*1000, run_id)
        for item in selected:
            name = item.get("name") if isinstance(item, dict) else str(item)
            if name in {s.name for s in discover()}:
                emit("skill-selection", name, "selected", 0, run_id)
    return {"mode": "planning-only", "skills": selected, "run_id": run_id}

@router.get("/events")
def events(request: Request, after: int = 0):
    authorize(request)
    from factory.telemetry import db
    from contextlib import closing
    import sqlite3
    with closing(db()) as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT * FROM events WHERE id>? AND kind IN ('skill-routing','skill-selection') ORDER BY id LIMIT 500", (max(0,after),))]

@router.get("/analytics")
def analytics(request: Request):
    authorize(request)
    from factory.telemetry import db
    from contextlib import closing
    with closing(db()) as c:
        return {"scope":"retained routing events only", "routing_runs":c.execute("SELECT COUNT(*) FROM events WHERE kind='skill-routing'").fetchone()[0], "selections":[{"skill":n,"count":v} for n,v in c.execute("SELECT name,COUNT(*) FROM events WHERE kind='skill-selection' GROUP BY name ORDER BY COUNT(*) DESC")], "execution_metrics_available":False}


@router.get("/skills/{name}/SKILL.md", response_class=PlainTextResponse)
def skill(name: str):
    try:
        return export_skill(name)
    except KeyError:
        raise HTTPException(404, "Unknown skill")
