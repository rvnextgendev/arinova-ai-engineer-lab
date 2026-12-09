import os, secrets
from pathlib import Path
from fastapi import APIRouter, HTTPException, Header, Depends
from pydantic import BaseModel
from factory.learning_v06 import Store, RULES

def authorize(x_learning_token: str = Header(default="")):
    token=os.getenv("DISHARI_LEARNING_TOKEN","")
    if os.getenv("DISHARI_LEARNING_V06","0")!="1" or not token or not secrets.compare_digest(token,x_learning_token):
        raise HTTPException(403,"Learning pilot disabled or unauthorized")

router=APIRouter(prefix="/api/learning-v06",dependencies=[Depends(authorize)])
def store():
    return Store(os.getenv("DISHARI_LEARNING_V06_DB",str(Path(__file__).parent/"learning_v06.db")))
def call(fn,*args):
    try: return fn(*args)
    except (ValueError,KeyError) as e: raise HTTPException(409,str(e)) from e
class Failure(BaseModel):
    category: str
class Approval(BaseModel):
    reviewer: str
@router.get("/snapshot")
def snapshot(): return store().snapshot()
@router.get("/categories")
def categories(): return RULES
@router.post("/candidates")
def propose(body:Failure): return {"id":call(store().propose,body.category)}
@router.get("/candidates/{v}/diff")
def compare(v:int): return {"diff":call(store().compare,v)}
@router.post("/candidates/{v}/validate")
def validate(v:int): return {"static_validated":call(store().validate,v),"sandbox_executed":False}
@router.post("/candidates/{v}/publish")
def publish(v:int,body:Approval):
    call(store().publish,v,body.reviewer)
    return {"pilot_published":True,"production_published":False}
@router.post("/rollback/{skill}")
def rollback(skill:str):
    call(store().rollback,skill)
    return {"rolled_back":True}
@router.get("/skills/{skill}")
def resolve(skill:str): return {"markdown":call(store().resolve,skill),"scope":"pilot"}

@router.post("/candidates/{v}/git-preview")
def git_preview(v:int):
    """Prepare a portable patch only; never mutate the running checkout."""
    import re, difflib
    from factory.skill_intelligence import ROOT
    registry=store()
    with registry.tx() as c:
        row=registry.row(c,v)
        skill=row["skill"]
        if row["state"]!="pilot-published" or registry.current(c,skill)!=v:
            raise HTTPException(409,"Candidate must be the active approved version")
    if not re.fullmatch(r"[a-z0-9-]+",skill):
        raise HTTPException(409,"Invalid skill name")
    p=ROOT/skill/"SKILL.md"
    if not p.is_file() or p.is_symlink() or p.parent.is_symlink():
        raise HTTPException(409,"Trusted physical skill required")
    original=p.read_text(encoding="utf-8")
    effective,active=registry.resolve_for_job(skill)
    if active!=v:
        raise HTTPException(409,"Active version changed")
    _,header,body=original.split("---\n",2)
    _,_,updated=effective.split("---\n",2)
    if body.strip()==updated.strip():
        raise HTTPException(409,"No new lesson to publish")
    match=re.search(r"(?m)^version: (\d+)\.(\d+)\.(\d+)$",header)
    if not match:
        raise HTTPException(409,"Missing semantic version")
    major,minor,patch=map(int,match.groups())
    version=f"{major}.{minor+1}.0"
    header=header[:match.start()]+f"version: {version}"+header[match.end():]
    content="---\n"+header+"---\n\n"+updated.strip()+"\n"
    path="dishari-nova-integrated/skills/"+skill+"/SKILL.md"
    diff="".join(difflib.unified_diff(original.splitlines(True),content.splitlines(True),fromfile="a/"+path,tofile="b/"+path))
    return {"skill":skill,"version":version,"candidate_id":v,"path":path,"content":content,"patch":diff,"git_committed":False,"sandbox_validated":False}
