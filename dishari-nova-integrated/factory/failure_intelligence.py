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

# Separate governed fallback workflow; legacy candidate APIs remain unchanged.
import hashlib, difflib, threading
from factory.skill_intelligence import ROOT, discover
fallback_lock=threading.RLock()

def get_record(ident):
    if not re.fullmatch(r"[a-f0-9]{32}",ident):
        raise HTTPException(404,"Unknown record")
    p=root()/(ident+".json")
    if not p.is_file(): raise HTTPException(404,"Unknown record")
    return json.loads(p.read_text(encoding="utf-8"))

class Mapping(BaseModel):
    category: str = Field(min_length=1,max_length=80)
    skill: str = Field(min_length=1,max_length=80)
    new_skill: bool = False
    lesson: str = Field(min_length=15,max_length=3000)
    tags: list[str] = Field(default_factory=list,max_length=20)
    description: str = Field(default="",max_length=250)
class Decision(BaseModel):
    reviewer: str = Field(min_length=1,max_length=100)
    approve: bool

def skill_path(name):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",name):
        raise HTTPException(400,"Use lowercase hyphenated skill name")
    p=ROOT/name/"SKILL.md"
    if ROOT.is_symlink() or p.parent.is_symlink() or p.is_symlink():
        raise HTTPException(409,"Symlink rejected")
    return p

@router.get("/mapping-options")
def mapping_options():
    return {"categories":sorted(set(RULES)|{"unknown","worker-lifecycle","missing-job"}|{r.get("fallback",{}).get("category","unknown") for r in records()}),
            "skills":[s.manifest() for s in discover()]}

@router.post("/records/{ident}/fallback")
def fallback_propose(ident:str,body:Mapping):
    with fallback_lock:
        record=get_record(ident)
        if record.get("fallback",{}).get("state") in {"approved","applied"}:
            raise HTTPException(409,"Approved proposal cannot be replaced")
        p=skill_path(body.skill)
        lesson=body.lesson.strip()
        if not lesson or not body.category.strip() or re.search(r"(?im)^---\s*$",lesson):
            raise HTTPException(400,"Invalid category or lesson")
        known={s.name for s in discover()}
        if body.new_skill:
            if body.skill in known or p.exists(): raise HTTPException(409,"Skill already exists")
            if not body.description.strip() or "\n" in body.description or "\r" in body.description or not body.tags or any(not re.fullmatch(r"[a-z0-9]+",t) for t in body.tags):
                raise HTTPException(400,"New skill requires one-line description and lowercase single-word tags")
            original=""
            content=f"---\nname: {body.skill}\ndescription: {body.description.strip()}\nversion: 1.0.0\ntags: {json.dumps(body.tags)}\n---\n\n{lesson}\n"
            version="1.0.0"
        else:
            if body.skill not in known or not p.is_file(): raise HTTPException(409,"Select a physical existing skill")
            original=p.read_text(encoding="utf-8")
            if lesson in original: raise HTTPException(409,"Lesson already present")
            _,header,core=original.split("---\n",2)
            m=re.search(r"(?m)^version: (\d+)\.(\d+)\.(\d+)$",header)
            if not m: raise HTTPException(409,"Missing version")
            version=f"{m[1]}.{int(m[2])+1}.0"
            header=header[:m.start()]+"version: "+version+header[m.end():]
            content="---\n"+header+"---\n"+core.rstrip()+"\n\n## Approved engineering learning\n\n"+lesson+"\n"
        if len(content.encode())>16000: raise HTTPException(409,"Skill exceeds core size limit")
        rel="dishari-nova-integrated/skills/"+body.skill+"/SKILL.md"
        record["fallback"]={"category":body.category.strip(),"skill":body.skill,"new_skill":body.new_skill,"version":version,
          "state":"pending_approval","base_sha256":hashlib.sha256(original.encode()).hexdigest(),"content":content,
          "patch":"".join(difflib.unified_diff(original.splitlines(True),content.splitlines(True),fromfile="/dev/null" if body.new_skill else "a/"+rel,tofile="b/"+rel))}
        save(record)
        return record

@router.post("/records/{ident}/fallback/decision")
def fallback_decision(ident:str,body:Decision):
    with fallback_lock:
        record=get_record(ident)
        f=record.get("fallback",{})
        if f.get("state")!="pending_approval" or not body.reviewer.strip(): raise HTTPException(409,"Pending proposal and reviewer required")
        f.update(state="approved" if body.approve else "rejected",reviewer=body.reviewer.strip(),reviewed_at=time.time())
        save(record)
        return record

@router.post("/records/{ident}/fallback/apply")
def fallback_apply(ident:str):
    with fallback_lock:
        record=get_record(ident)
        f=record.get("fallback",{})
        if f.get("state")!="approved": raise HTTPException(409,"Approval required")
        if os.getenv("DISHARI_SKILL_FILE_WRITE")!="1": raise HTTPException(403,"Local skill writes disabled; enable DISHARI_SKILL_FILE_WRITE")
        p=skill_path(f["skill"])
        original=p.read_text(encoding="utf-8") if p.is_file() else ""
        if hashlib.sha256(original.encode()).hexdigest()!=f["base_sha256"] or (f["new_skill"] and p.exists()):
            raise HTTPException(409,"Skill changed since proposal; review a fresh proposal")
        p.parent.mkdir(parents=True,exist_ok=True)
        backup=root()/(ident+".skill-backup")
        backup.write_text(original,encoding="utf-8")
        tmp=p.parent/("."+ident+".tmp")
        with tmp.open("x",encoding="utf-8",newline="\n") as out: out.write(f["content"])
        tmp.replace(p)
        f.update(state="applied",applied_at=time.time(),git_committed=False,sandbox_validated=False)
        save(record)
        return record
