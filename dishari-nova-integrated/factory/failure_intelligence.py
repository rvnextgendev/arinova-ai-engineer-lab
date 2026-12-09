"""Opt-in failure inbox. Persist sanitized categories, never raw logs."""
import os, json, uuid, re, time
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from factory.learning_api_v06 import authorize, store
from factory.learning_v06 import RULES

router=APIRouter(prefix="/api/failure-intelligence",dependencies=[Depends(authorize)])
def root():
    p=Path(os.getenv("DISHARI_FAILURE_DIR",str(Path(__file__).parent/"failure-records")))
    p.mkdir(parents=True,exist_ok=True)
    return p
def save(record):
    p=root()/(record["id"]+".json")
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(record,indent=2),encoding="utf-8")
    tmp.replace(p)
def capture(category,source,job_id="",candidate_id=None):
    if os.getenv("DISHARI_LEARNING_CAPTURE")!="1" or os.getenv("DISHARI_LEARNING_V06")!="1":
        return None
    category=category if category in RULES or category in {"worker-lifecycle","missing-job","unknown"} else "unknown"
    record={"id":uuid.uuid4().hex,"created_at":time.time(),"category":category,
            "source":source if source in {"codegen","factory"} else "factory",
            "job_id":job_id if re.fullmatch(r"[a-f0-9]{32}",job_id) else "",
            "candidate_id":candidate_id,"status":"awaiting_review",
            "proposed_action":RULES[category][1] if category in RULES else "Investigate infrastructure or unknown failure; reproduce before proposing a fix."}
    save(record)
    return record["id"]
@router.get("/records")
def records():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(root().glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:200]]
@router.post("/records/{ident}/review")
def review(ident:str):
    if not re.fullmatch(r"[a-f0-9]{32}",ident):
        raise HTTPException(404,"Unknown record")
    p=root()/(ident+".json")
    if not p.is_file(): raise HTTPException(404,"Unknown record")
    record=json.loads(p.read_text(encoding="utf-8"))
    record["status"]="reviewed"
    save(record)
    return record

from pydantic import BaseModel, Field
class Investigation(BaseModel):
    category: str
    evidence: str = Field(min_length=10,max_length=2000)
@router.post("/records/{ident}/propose")
def propose_reviewed(ident:str,body:Investigation):
    if not re.fullmatch(r"[a-f0-9]{32}",ident):
        raise HTTPException(404,"Unknown record")
    p=root()/(ident+".json")
    if not p.is_file(): raise HTTPException(404,"Unknown record")
    record=json.loads(p.read_text(encoding="utf-8"))
    if record.get("candidate_id"):
        return record
    if record["status"]!="reviewed":
        raise HTTPException(409,"Acknowledge review first")
    if body.category not in RULES:
        raise HTTPException(409,"Choose a supported category after investigation")
    try:
        candidate=store().propose(body.category)
    except (ValueError,KeyError) as exc:
        raise HTTPException(409,str(exc)) from exc
    record.update(candidate_id=candidate,reviewed_category=body.category,
                  status="candidate_pending",proposed_action=RULES[body.category][1])
    # Evidence is required for reviewer deliberation but not persisted as raw text.
    save(record)
    return record
