"""Local supervised agent planning. No generated code is executed."""
import sqlite3
import json
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from factory.providers import registry
router=APIRouter(prefix="/api/agents")
DB=Path(__file__).parent/"agents.db"

def connect():
    c=sqlite3.connect(DB)
    c.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, task TEXT, provider TEXT, state TEXT, result TEXT)")
    return c

class Task(BaseModel):
    task: str = Field(min_length=5,max_length=4000)
    provider: str = "extractive"

@router.post("/jobs")
def create(task:Task):
    if task.provider not in registry.names("llm"):
        raise HTTPException(400,"Provider unavailable")
    key=uuid4().hex
    with connect() as c:
        c.execute("INSERT INTO jobs VALUES (?,?,?,?,?)",(key,task.task,task.provider,"pending",None))
    return {"id":key,"state":"pending"}

def transition(key,old,new):
    with connect() as c:
        n=c.execute("UPDATE jobs SET state=? WHERE id=? AND state=?",(new,key,old)).rowcount
        if not n: raise HTTPException(409,"Invalid job transition")
    return {"id":key,"state":new}

@router.post("/jobs/{key}/approve")
def approve(key:str): return transition(key,"pending","approved")

@router.post("/jobs/{key}/cancel")
def cancel(key:str):
    with connect() as c:
        n=c.execute("UPDATE jobs SET state='cancelled' WHERE id=? AND state IN ('pending','approved','failed')",(key,)).rowcount
        if not n: raise HTTPException(409,"Cannot cancel this job")
    return {"id":key,"state":"cancelled"}

@router.post("/jobs/{key}/retry")
def retry(key:str): return transition(key,"failed","pending")

@router.post("/jobs/{key}/run")
def run(key:str):
    transition(key,"approved","running")
    with connect() as c:
        task,provider=c.execute("SELECT task,provider FROM jobs WHERE id=?",(key,)).fetchone()
    try:
        from factory.intelligence import dna
        report=dna()
        context=json.dumps({"task":task,"files":[f["path"] for f in report["files"]][:80],"instructions":"Propose implementation steps, affected files and tests. Do not execute commands."})
        if __import__("importlib.util",fromlist=["find_spec"]).find_spec("langgraph") is not None:
            from factory.orchestration import graph_plan
            result=json.dumps(graph_plan(task,provider),ensure_ascii=False)
        elif provider=="extractive":
            result="Review requirements; inspect relevant inventoried files; propose changes; add tests; request human review. No code executed."
        else:
            result=registry.resolve("llm",provider)().answer("Propose a supervised engineering plan",context)
        state="review_required"
    except Exception:
        result="Planning failed; check local provider and repository availability."
        state="failed"
    with connect() as c:
        c.execute("UPDATE jobs SET state=?,result=? WHERE id=?",(state,result,key))
    return {"id":key,"state":state,"result":result}

@router.get("/jobs")
def jobs():
    with connect() as c:
        return [dict(zip(("id","task","provider","state","result"),r)) for r in c.execute("SELECT * FROM jobs ORDER BY rowid DESC LIMIT 100")]
