"""Local, opt-in human review. Immutable revisions; existing workflows remain independent.

The demo role identity is deliberately required. This is not production tenant RBAC.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager, nullcontext
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, ConfigDict
from . import demo_auth, codegen, governance, governed_git, governed_ci
from .review import authorize

router = APIRouter()
ROOT = Path(__file__).resolve().parents[1]
MENU = "Human Control Center"
STAGES = {"developer": "developer", "qa": "qa", "security": "admin",
          "devops": "devops", "release": "release"}
NEXT = {"qa": "security", "security": "devops", "devops": "release", "release": "approved"}
# Opt-in role lifecycle. Legacy review keeps its original DevOps/release path.
GOVERNED_STAGES = {"developer": "developer", "publish_failed": "developer", "engineering": "engineering", "qa": "qa",
                   "security": "security_reviewer", "product_owner": "product_owner", "release": "release"}
GOVERNED_NEXT = {"engineering": "qa", "qa": "security", "security": "product_owner",
                 "product_owner": "release", "release": "approved"}
GOVERNED_CHECKS = {
    "engineering": ["Reviewed architecture and affected interfaces", "Reviewed maintainability and automated test evidence"],
    "qa": ["Reviewed automated test results for this revision", "Executed and documented relevant regression and negative scenarios"],
    "security": ["Reviewed credential-pattern findings and input validation", "Reviewed relevant dependencies, permissions and security risks; documented limitations"],
    "release": ["Verified all required role decisions and acceptance scenarios", "Reviewed release scope, test evidence and outstanding risks"],
}
_PUBLISH_WORKERS=set()
_PUBLISH_LOCK=threading.Lock()
_CI_RELEASE_LOCK=threading.Lock()

def governed(case):
    return case.get("workflow") == "governed"

def checklist(case):
    if not governed(case):
        return []
    if case["kind"] != "code":
        return case.get("criteria", []) if case.get("draft_id") else []
    if case["state"] == "product_owner":
        return case.get("criteria", [])
    checks=list(GOVERNED_CHECKS.get(case["state"], []))
    if case.get("pr_target") and case["state"]=="qa": checks.append("Verified the exact draft PR commit and relevant branch regression evidence")
    return checks

def decision_record(case, user, body, phase):
    record={"phase": phase, "actor": user["username"], "role": user["role"],
            "revision": case.get("revision"), "digest": case.get("digest") or case.get("draft_digest"),
            "validation_job": case.get("validation_job"), "checks": list(body.checks),
            "evidence": body.comment, "at": time.time()}
    if case.get("pr_target"): record["pr_target"]=case["pr_target"]
    if case.get("publication",{}).get("status")=="published":
        record["publication"]={k:case["publication"][k] for k in ("number","commit","branch","url")}
    return record

def check_attestations(case, body):
    expected = checklist(case)
    ensure(expected and len(body.checks) == len(expected) and set(body.checks) == set(expected),
           "Complete every required checklist item for the exact review before approving")
    ensure(len(body.comment.strip()) >= 10, "Record specific review evidence or findings (at least 10 characters)", 422)

DRAFT_GATES = {"requirement","architecture","budget"}
TASKS = {"requirement": "manager", "architecture": "manager", "budget": "manager",
         "security": "admin", "incident": "devops", "learning": "admin", "release": "release"}
ALLOWED = {".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".cfg", ".ini"}
MAX_FILES = 80
MAX_FILE = 100_000
MAX_BYTES = 2_000_000
ID = re.compile(r"[a-f0-9]{32}")
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1,10)), *(f"lpt{i}" for i in range(1,10))}


def db_path():
    return Path(os.getenv("DISHARI_HUMAN_REVIEW_DB", str(codegen.ROOT/"human-review.db")))


@contextmanager
def tx():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as c:
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, job_id TEXT UNIQUE, data TEXT NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS revisions (case_id TEXT, number INTEGER, files TEXT, digest TEXT, editor TEXT, at REAL, PRIMARY KEY(case_id,number))")
        c.execute("CREATE TABLE IF NOT EXISTS gates (job_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, revision INTEGER NOT NULL, digest TEXT NOT NULL, allowed INTEGER NOT NULL DEFAULT 0)")
        c.execute("BEGIN IMMEDIATE")
        yield c


def auth(request, mutate=False):
    authorize(request)
    if not demo_auth.enabled() or not demo_auth.local(request):
        raise HTTPException(403, "Human review requires local role login")
    user = getattr(request.state, "demo_identity", None)
    if not user or user["role"] not in demo_auth.ROLES:
        raise HTTPException(401, "Sign in with an assigned role")
    if mutate and (not demo_auth.origin_ok(request) or request.headers.get("X-Nova-Human-Review") != "1"):
        raise HTTPException(403, "Same-origin Human Control Center request required")
    return user


def ensure(condition, message, status=409):
    if not condition:
        raise HTTPException(status, message)


def get(c, ident):
    ensure(ID.fullmatch(ident), "Unknown review", 404)
    row = c.execute("SELECT data FROM cases WHERE id=?", (ident,)).fetchone()
    ensure(row, "Unknown review", 404)
    return json.loads(row[0])


def put(c, case):
    c.execute("UPDATE cases SET data=? WHERE id=?", (json.dumps(case), case["id"]))


def append(case, actor, action, comment=""):
    case["version"] += 1
    case["updated"] = time.time()
    case["audit"].append({"at": case["updated"], "actor": actor["username"], "role": actor["role"],
                          "action": action, "comment": comment, "revision": case.get("revision")})


def stage(case, state):
    case["state"] = state
    case["owner"] = (GOVERNED_STAGES if governed(case) else STAGES).get(state, "")
    case["due"] = time.time()+case["sla_hours"]*3600 if case["owner"] else None


def check_version(case, version):
    ensure(version == case["version"], "Review changed; refresh before acting")


def can_read(case, user):
    if user["role"] in {"engineering","security_reviewer","product_owner"} and not governed(case): return False
    return case["kind"] == "code" or user["role"] in {"admin", "management", case["assigned"]}


def can_source(case, user):
    return can_read(case,user) and case["kind"] == "code" and user["role"] in {"admin", "developer", "qa", "engineering", "security_reviewer"}


def require_actor(case, user):
    ensure(case["owner"] == user["role"], "Decision reserved for the assigned role", 403)


def summary(case):
    keys = ("id","kind","title","job_id","state","owner","assigned","version","revision","created","updated",
            "due","sla_hours","escalated","validation_job","evidence_ref","priority","learning_candidate","draft_id","workflow")
    result = {k:case.get(k) for k in keys}
    if case.get("pr_target"): result["publication_status"]=case.get("publication",{}).get("status","pending")
    result["overdue"] = bool(case.get("due") and time.time() > case["due"] and case["state"] not in {"resolved","returned","approved"})
    return result


def read_revision(c, case, number):
    row = c.execute("SELECT files,digest,editor,at FROM revisions WHERE case_id=? AND number=?", (case["id"],number)).fetchone()
    ensure(row, "Revision not found",404)
    return {"number":number,"files":json.loads(row["files"]),"digest":row["digest"],"editor":row["editor"],"at":row["at"]}


def file_digest(files):
    # Canonical review digest, independent of OS path sort ordering. Delivery uses a separate harness digest.
    h = hashlib.sha256()
    for name, text in sorted(files.items()):
        h.update(name.encode()+b"\0"+hashlib.sha256(text.encode("utf-8")).digest())
    return h.hexdigest()


def valid_review_path(name):
    parts=name.split("/")
    return (len(name)<=200 and all(PART.fullmatch(p) and p not in {".",".."} and not p.endswith(".")
            and p.split(".")[0].lower() not in RESERVED and p.lower() not in {"__pycache__","node_modules","venv"} for p in parts)
            and PurePosixPath(name).suffix.lower() in ALLOWED
            and not any(s in name.lower() for s in ("secret","credential","password","token")))


def review_path_details(names):
    # Filenames are untrusted. Escape control characters, bound the diagnostic,
    # and do not expose potentially sensitive filenames.
    displayed=[]
    for name in names[:8]:
        if any(s in name.lower() for s in ("secret","credential","password","token")):
            displayed.append("[sensitive filename redacted]")
        else:
            displayed.append(ascii(name[:200]))
    if len(names)>8:
        displayed.append(f"(and {len(names)-8} more)")
    return ", ".join(displayed)


def checked_files(files, allow_empty=False):
    ensure(isinstance(files,dict) and len(files)<=MAX_FILES and (allow_empty or files), "Expected bounded text source files",422)
    paths=set()
    total=0
    for name,text in files.items():
        ensure(valid_review_path(name), "Unsafe or unsupported source path: "+review_path_details([name]),422)
        folded=name.casefold()
        ensure(folded not in paths and not any(folded.startswith(p+"/") or p.startswith(folded+"/") for p in paths),
               "Colliding source paths",422)
        paths.add(folded)
        ensure(isinstance(text,str) and "\x00" not in text,"Only UTF-8 text source is supported",422)
        try: size=len(text.encode("utf-8"))
        except UnicodeError: raise HTTPException(422,"Invalid UTF-8 source")
        total+=size
        ensure(size<=MAX_FILE and total<=MAX_BYTES,"Revision exceeds text size limits",413)
    return files


def snapshot_files(ident):
    root=codegen.ROOT/ident
    ensure(root.is_dir() and not root.is_symlink() and root.resolve().parent==codegen.ROOT.resolve(), "Job workspace is unavailable",409)
    # Validate all visible source paths. Do not follow symlinks or include hidden files.
    try: inventory=codegen.harness.inventory(root)
    except (OSError,RuntimeError) as e: raise HTTPException(409,"Unsafe or unreadable workspace inventory") from e
    invalid=[name for name in inventory if not valid_review_path(name)]
    ensure(not invalid, "Unsupported workspace file(s): "+review_path_details(invalid)+
           ". Generate a fresh approved job with valid source filenames; do not alter the original workspace.",409)
    files={}
    for name in inventory:
        path=root/name
        ensure(path.resolve().is_relative_to(root.resolve()),"Unsafe workspace file path",409)
        ensure(path.stat().st_size<=MAX_FILE and len(files)<MAX_FILES,"Workspace exceeds review limit",413)
        try: files[name]=path.read_bytes().decode("utf-8")
        except (UnicodeError,OSError): raise HTTPException(409,"Workspace is not a readable text snapshot: "+review_path_details([name]))
    return checked_files(files,allow_empty=True)


def revision(c, case, files, actor):
    number=case["revision"]+1
    digest=file_digest(files)
    c.execute("INSERT INTO revisions VALUES (?,?,?,?,?,?)",(case["id"],number,json.dumps(files),digest,actor["username"],time.time()))
    case["revision"]=number
    case["digest"]=digest
    case["validation"]=None
    case["validation_job"]=None
    if governed(case):
        case["decisions"] = {}
        case.pop("publication",None)


def base_case(kind,title,assigned,actor,hours,ref,priority):
    now=time.time()
    return {"id":uuid.uuid4().hex,"kind":kind,"title":title,"assigned":assigned,"owner":assigned,
            "created":now,"updated":now,"sla_hours":hours,"due":now+hours*3600,"priority":priority,
            "version":0,"state":"pending","revision":None,"job_id":None,"evidence_ref":ref,"audit":[],"escalated":False}


def insert(c,case):
    c.execute("INSERT INTO cases VALUES (?,?,?)",(case["id"],case.get("job_id"),json.dumps(case)))


def draft_digest(config,spec):
    return hashlib.sha256(json.dumps([config,spec],sort_keys=True,separators=(",",":")).encode()).hexdigest()


def require_draft_gates(ident,config,spec):
    """Optional pre-generation gates bind to the approved config + spec, not mutable notes."""
    path=db_path()
    if not path.exists():
        return False
    try:
        with sqlite3.connect(path,timeout=5) as c:
            cases=[json.loads(row[0]) for row in c.execute("SELECT data FROM cases WHERE job_id IS NULL")]
    except sqlite3.Error as e:
        raise HTTPException(503,"Human review registry unavailable") from e
    bound=[x for x in cases if x.get("draft_id")==ident]
    digest=draft_digest(config,spec)
    # A governed intake task cannot be bypassed by creating a later legacy task.
    controlled=[x for x in bound if governed(x)]
    if controlled:
        latest=max((x for x in controlled if x.get("draft_digest")==digest),key=lambda x:x["created"],default=None)
        ensure(latest and latest["state"]=="resolved" and latest.get("pm_decision"),
               "Governed lifecycle requires PM approval of exact requirement and acceptance scenarios")
    for kind in {x["kind"] for x in bound}:
        relevant=[x for x in bound if x["kind"]==kind and x.get("draft_digest")==digest]
        latest=max(relevant,key=lambda x:x["created"],default=None)
        ensure(latest and latest["state"]=="resolved","Human "+kind+" gate requires approval of the exact current draft")
    return bool(controlled)


def governed_intake(c, approval_id, digest=None):
    if not approval_id:
        return None
    tasks=[json.loads(r[0]) for r in c.execute("SELECT data FROM cases WHERE job_id IS NULL")]
    matches=[t for t in tasks if governed(t) and t.get("draft_id")==approval_id
             and (digest is None or t.get("draft_digest")==digest)]
    return max(matches,key=lambda t:t["created"],default=None)

def gate_status(job):
    """Display-only state for the legacy monitor; the server still enforces delivery."""
    if job.get("governed_lifecycle"): return "blocked"
    path=db_path()
    if not path.exists():
        return "blocked" if (job.get("human_review_id") or job.get("human_review_enrolled")) else None
    try:
        with sqlite3.connect(path,timeout=5) as c:
            row=c.execute("SELECT allowed,digest FROM gates WHERE job_id=?",(job["id"],)).fetchone()
            if governed_intake(c,job.get("approval_id")): return "blocked"
        if row:
            return "approved" if row[0] and job.get("human_review_id") and row[1]==job.get("digest") else "blocked"
    except sqlite3.Error:
        return "blocked" if (job.get("human_review_id") or job.get("human_review_enrolled")) else None
    return "blocked" if (job.get("human_review_id") or job.get("human_review_enrolled")) else None


def delivery_guard(job):
    """Called inside codegen.LOCK. No DB is created for legacy delivery.
    An opted-in original is never delivered; only exact gated child revision may pass.
    """
    ensure(not job.get("governed_lifecycle"),"Governed lifecycle uses its own optional draft PR policy; legacy Git delivery disabled")
    ensure(not job.get("human_review_enrolled"),"Original job enrolled in human review; only an approved revision may deliver")
    path=db_path()
    if not path.exists():
        ensure(not job.get("human_review_id"),"Human review evidence unavailable")
        return
    try:
        with sqlite3.connect(path,timeout=5) as c:
            row=c.execute("SELECT allowed,digest FROM gates WHERE job_id=?",(job["id"],)).fetchone()
            ensure(not governed_intake(c,job.get("approval_id")), "Governed lifecycle uses its own optional draft PR policy; legacy Git delivery disabled")
    except sqlite3.Error as e:
        raise HTTPException(503,"Human review gate unavailable; delivery blocked") from e
    if row:
        ensure(row[0] and job.get("human_review_id") and row[1]==job.get("digest"),"Human review gates not satisfied")
    elif job.get("human_review_id"):
        raise HTTPException(409,"Human review approval missing")


class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid")
class OpenCode(Strict):
    job_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    title: str = Field(min_length=1,max_length=150)
    comment: str = Field(min_length=3,max_length=1000)
    sla_hours: int = Field(default=24,ge=1,le=168)
    workflow: str = Field(default="legacy", pattern="^(legacy|governed)$")
class OpenTask(Strict):
    kind: str
    title: str = Field(min_length=1,max_length=150)
    evidence: str = Field(min_length=3,max_length=1000)
    evidence_ref: str = Field(default="",max_length=200)
    priority: str = "medium"
    bind_draft: bool = False
    workflow: str = Field(default="legacy", pattern="^(legacy|governed)$")
    criteria: list[str] = Field(default_factory=list,max_length=20)
    publish_pr: bool = False
    sla_hours: int = Field(default=24,ge=1,le=168)
class Edit(Strict):
    version: int
    files: dict[str,str]
    comment: str = Field(min_length=3,max_length=1000)
class Decision(Strict):
    version: int
    action: str
    comment: str = Field(min_length=3,max_length=1000)
    checks: list[str] = Field(default_factory=list,max_length=20)
class Learning(Strict):
    version:int
    category:str
    comment:str=Field(min_length=3,max_length=1000)


@router.get("/human-review",response_class=HTMLResponse)
def page(request:Request):
    auth(request)
    return HTMLResponse((ROOT/"docs"/"Human_Control_Center.html").read_text(encoding="utf-8"))


@router.get("/api/human-review")
def listing(request:Request):
    user=auth(request)
    with tx() as c:
        cases=[json.loads(r[0]) for r in c.execute("SELECT data FROM cases")]
    items=[summary(x) for x in cases if can_read(x,user)]
    return {"role":user["role"],"username":user["username"],"cases":sorted(items,key=lambda x:x["updated"],reverse=True),
            "task_roles":TASKS,"code_gates":STAGES,"governed_gates":GOVERNED_STAGES,"scope":"Local review workflow; external operational tasks are evidence/decision records only."}


@router.get("/api/human-review/{ident}")
def detail(ident:str,request:Request):
    user=auth(request)
    with tx() as c:
        case=get(c,ident)
        ensure(can_read(case,user),"Review not assigned to this role",403)
        result={**summary(case),"audit":case["audit"],"description":case["description"],
                "validation":case.get("validation"),"can_decide":case["owner"]==user["role"],
                "can_edit":case["kind"]=="code" and case["state"]=="developer" and user["role"]=="developer"}
        if governed(case):
            result.update(criteria=case.get("criteria",[]),checklist=checklist(case),decisions=case.get("decisions",{}),
                          pm_decision=case.get("pm_decision"),requirement=case.get("requirement"),
                          release_ready=case["kind"]=="code" and case["state"]=="approved",
                          release_boundary=("CI-backed release; explicit merge controls if approved and enabled; artifact delivery only." if (case.get("pr_target") or {}).get("ci") else "Draft feature-branch PR only; no merge or deployment." if case.get("pr_target") else "Human release readiness only; no Git push, merge or deployment."),
                          pr_target=case.get("pr_target"),publication=case.get("publication"))
            if case["kind"]=="code":
                result["phase_names"]=["requirement","developer","validating"]+(["publishing"] if case.get("pr_target") else [])+["engineering","qa","security","product_owner","release","approved"]
        if can_source(case,user):
            current=read_revision(c,case,case["revision"])
            original=read_revision(c,case,0)
            result.update(files=current["files"],original=original["files"],digest=current["digest"],
                          revisions=[dict(r) for r in c.execute("SELECT number,digest,editor,at FROM revisions WHERE case_id=? ORDER BY number",(ident,))])
        if not governed(case) and case.get("validation_job") and case["state"]=="approved":
            result["delivery_ready"]=True
            child=codegen.JOBS.get(case["validation_job"]) or codegen.archived(case["validation_job"])
            if child:
                result["delivery_status"]=child["status"]
                result["delivery_ready"]=child["status"]=="passed" and not child.get("archived")
        return result


@router.post("/api/human-review/code",status_code=201)
def open_code(body:OpenCode,request:Request):
    user=auth(request,True)
    ensure(user["role"]=="admin","Only admin enrolls a job in the controlled review",403)
    with codegen.LOCK:
        job=codegen.JOBS.get(body.job_id) or codegen.archived(body.job_id)
        ensure(job and job["status"] in {"failed","passed","cancelled"},"Select a finished undelivered job")
        ensure(job.get("mode") in {"local","new","existing"} and not job.get("human_review_id"),
               "Unsupported engineering job")
        ensure(job.get("approval_id"),"A consumed approved requirement is required")
        from .requirement_review import read
        approved=read(job["approval_id"])
        ensure(approved["state"]=="consumed" and approved["spec"]==job.get("approved_rtf"),
               "Original approval evidence missing or changed")
        files=snapshot_files(body.job_id)
        if job["status"]=="passed":
            ensure(codegen.source_digest(codegen.ROOT/body.job_id)==job.get("digest"),"Original source changed after evaluation")
        case=base_case("code",body.title,"developer",user,body.sla_hours,body.job_id,"high")
        case.update(job_id=body.job_id,state="developer",revision=-1,description=body.comment,config=approved["config"],
                    approval_id=job["approval_id"],original_acceptance=job.get("harness",{}).get("acceptance",{}).get("status"),
                    learning_candidate=None)
        with tx() as c:
            pm=governed_intake(c,job["approval_id"])
            if body.workflow=="governed" or job.get("governed_lifecycle") or pm:
                ensure(pm and pm["state"]=="resolved" and pm.get("pm_decision")
                       and pm["draft_digest"]==draft_digest(approved["config"],approved["spec"]),
                       "Create and approve a governed PM requirement task with acceptance scenarios before generating this job")
                case.update(workflow="governed",criteria=pm["criteria"],pm_decision=pm["pm_decision"],
                            requirement=pm["requirement"],decisions={})
                if pm.get("pr_target"):
                    target=pm["pr_target"]
                    ensure(job.get("mode")==target["mode"],"GitHub target mode differs from approved intake")
                    if target["mode"]=="existing":
                        ensure(job.get("base_sha")==target["base_sha"],"Generated code used a different base commit; rerun from approved intake")
                    case["pr_target"]=target
            ensure(job.get("mode")!="existing" or case.get("pr_target"),"Existing project review requires governed PR intake")
            ensure(not c.execute("SELECT 1 FROM cases WHERE job_id=?",(body.job_id,)).fetchone(),"Job already enrolled")
            revision(c,case,files,user)
            append(case,user,"Original job enrolled; original delivery blocked",body.comment)
            insert(c,case)
            c.execute("INSERT INTO gates VALUES (?,?,?,?,0)",(body.job_id,case["id"],0,case["digest"]))
        job["human_review_enrolled"]=case["id"]
    if not job.get("archived"):
        codegen.archive(job)
    return summary(case)


@router.post("/api/human-review/task",status_code=201)
def open_task(body:OpenTask,request:Request):
    user=auth(request,True)
    ensure(user["role"]=="admin","Only admin creates operational review tasks",403)
    ensure(body.kind in TASKS and body.priority in {"low","medium","high","critical"},"Unknown task kind or priority",422)
    case=base_case(body.kind,body.title,TASKS[body.kind],user,body.sla_hours,body.evidence_ref,body.priority)
    case["description"]=body.evidence
    if body.workflow=="governed":
        ensure(body.kind=="requirement" and body.bind_draft,"Governed intake must bind a requirement draft",422)
        criteria=[x.strip() for x in body.criteria]
        ensure(criteria and all(3<=len(x)<=500 for x in criteria) and len(set(criteria))==len(criteria),
               "Enter distinct acceptance scenarios (3–500 characters each)",422)
        case.update(workflow="governed",criteria=criteria)
    else:
        ensure(not body.criteria and not body.publish_pr,"Acceptance scenarios and PR publication require governed intake",422)
    # Serialize enrollment against codegen.start/consume, so a bound task cannot
    # claim to gate a job which already consumed the draft.
    with (codegen.LOCK if body.bind_draft else nullcontext()):
        if body.bind_draft:
            ensure(body.kind in DRAFT_GATES and ID.fullmatch(body.evidence_ref),"Use a requirement, architecture or budget task with a valid draft ID",422)
            from .requirement_review import read
            draft=read(body.evidence_ref)
            ensure(draft["state"] in {"pending","approved"},"Only unconsumed drafts can receive a gate")
            case["draft_id"]=draft["id"]
            case["draft_digest"]=draft_digest(draft["config"],draft["spec"])
            if governed(case):
                ensure(draft["config"].get("mode") in ({"local","new","existing"} if body.publish_pr else {"local","new"}),
                       "Existing Python projects require the governed PR policy",422)
                if body.publish_pr:
                    try: case["pr_target"]=governed_git.capture_target(draft["config"])
                    except governed_git.PublicationError as exc: raise HTTPException(409,str(exc)) from exc
                case["requirement"]={"config":draft["config"],"spec":draft["spec"]}
        append(case,user,"Assigned exact-draft generation gate" if body.bind_draft else "Assigned operational decision task")
        with tx() as c: insert(c,case)
    return summary(case)


@router.post("/api/human-review/{ident}/edit")
def edit(ident:str,body:Edit,request:Request):
    user=auth(request,True)
    checked_files(body.files)
    with tx() as c:
        case=get(c,ident);check_version(case,body.version);require_actor(case,user)
        ensure(case["kind"]=="code" and case["state"]=="developer","Developer revision not editable")
        ensure(user["role"]=="developer","Developer role required",403)
        if file_digest(body.files)==case["digest"]:
            raise HTTPException(409,"No source changes to save")
        revision(c,case,body.files,user)
        case["last_editor"]=user["username"]
        stage(case,"developer")
        append(case,user,"Saved immutable revision; previous validation invalidated",body.comment)
        put(c,case)
    return summary(case)


@router.get("/api/human-review/{ident}/export")
def export(ident:str,request:Request):
    user=auth(request)
    with tx() as c:
        case=get(c,ident);ensure(can_source(case,user),"Source export forbidden",403)
        files=read_revision(c,case,case["revision"])["files"]
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for name,text in files.items(): z.writestr(name,text.encode())
    buf.seek(0)
    return StreamingResponse(buf,media_type="application/zip",
                             headers={"Content-Disposition":f'attachment; filename="nova-review-{ident}-r{case["revision"]}.zip"'})


def run_validation(case,job,files,actor):
    checks={"syntax_and_unit_tests":"pending","independent_acceptance":"pending","security_heuristics":"pending","source_integrity":"pending"}
    error=None
    launch_publication=False
    try:
        from .v04_harness import acceptance
        from .governance import inspect_text
        findings={name:inspect_text(text,"output")["findings"] for name,text in files.items() if not inspect_text(text,"output")["allowed"]}
        checks["security_heuristics"]="failed" if findings else "passed"
        checks["findings"]=findings
        ensure(not findings,"Potential security findings; correct source before validation")
        requirement=case["config"]["requirements"]
        script,contract=acceptance(job["repository"],requirement)
        checks["acceptance_contract"]=contract
        if case.get("original_acceptance") not in {None,"not_configured"}:
            ensure(script,"Original independent acceptance contract is unavailable")
        checks["independent_acceptance"]="pending" if script else "not_configured"
        checks["syntax_and_unit_tests"]="passed" if codegen.run_container(job,"evaluate",codegen.CHECK,[],"none")==0 else "failed"
        ensure(checks["syntax_and_unit_tests"]=="passed","Compilation or discoverable unit tests failed")
        if script:
            checks["independent_acceptance"]="passed" if codegen.run_container(job,"acceptance",script,[],"none")==0 else "failed"
            ensure(checks["independent_acceptance"]=="passed","Independent acceptance failed")
        checks["source_integrity"]="passed" if snapshot_files(job["id"])==files else "failed"
        ensure(checks["source_integrity"]=="passed","Reviewed source changed during validation")
        job["digest"]=codegen.source_digest(codegen.ROOT/job["id"])
        codegen.event(job,"Compilation and generated unit tests passed")
    except Exception as exc:
        error=str(exc.detail if isinstance(exc,HTTPException) else exc)[:500]
        codegen.event(job,"Human revision validation failed",error=error)
    finally:
        with codegen.LOCK:
            job.update(status="failed" if error else "passed",stage="failed" if error else "passed",
                       finished_at=time.time(),harness={"validation":"failed" if error else "passed",
                       "acceptance":{"status":checks["independent_acceptance"]},"human_review":checks})
        codegen.archive(job)
        try:
            from .telemetry import emit
            emit("evaluation","human_revision",job["status"],(time.time()-job["started_at"])*1000,job["id"])
        except Exception: pass
        with tx() as c:
            current=get(c,case["id"])
            if current["state"]=="validating" and current["validation_job"]==job["id"]:
                current["validation"]={**checks,"error":error,"digest":case["digest"],"revision":case["revision"],
                                       "job_id":job["id"],"delivery_digest":job.get("digest"),"finished_at":time.time()}
                if not error and current.get("pr_target"):
                    stage(current,"publishing")
                    current["publication"]={"status":"publishing","revision":current["revision"],"digest":current["digest"],
                                            "validation_job":job["id"],"attempt":1}
                    with _PUBLISH_LOCK: _PUBLISH_WORKERS.add(current["id"])
                    launch_publication=True
                else:
                    stage(current,"developer" if error else "engineering" if governed(current) else "qa")
                if not error:
                    c.execute("UPDATE gates SET digest=? WHERE job_id=? AND case_id=? AND revision=?",
                              (job["digest"],job["id"],case["id"],case["revision"]))
                append(current,{"username":"validation-worker","role":"system"},
                       "Validation failed" if error else "Validation passed; publishing draft PR" if launch_publication else "Validation passed; awaiting "+current["owner"],error or "")
                put(c,current)
        if launch_publication:
            run_publication(case["id"])


def exact_validation(case):
    evidence=case.get("validation") or {}
    ensure(evidence.get("digest")==case["digest"] and evidence.get("revision")==case["revision"]
           and evidence.get("job_id")==case["validation_job"] and not evidence.get("error")
           and evidence.get("source_integrity")=="passed" and evidence.get("syntax_and_unit_tests")=="passed",
           "Exact passing validation required")
    return evidence


def run_publication(ident):
    """No source execution, remote mutations outside SQLite transaction. Retry reconciles ref/PR."""
    try:
        with tx() as c:
            case=get(c,ident)
            ensure(case["state"]=="publishing" and case.get("pr_target"),"Publication no longer assigned")
            publication=case["publication"]
            try:
                exact_validation(case)
                rev=read_revision(c,case,case["revision"])
                files=checked_files(rev["files"])
                ensure(file_digest(files)==case["digest"]==rev["digest"],"Saved revision no longer matches validated digest")
            except HTTPException as exc:
                case["publication"]={**publication,"status":"failed","error":str(exc.detail)[:400]}
                stage(case,"publish_failed")
                append(case,{"username":"github-worker","role":"system"},"Publication blocked by revision integrity",str(exc.detail)[:400])
                put(c,case)
                return
        try:
            result=governed_git.publish(case["pr_target"],ident,case["revision"],case["digest"],files)
            if case["pr_target"].get("ci"):
                try: result["ci_trigger"]=governed_ci.request_feature(case["pr_target"],result)
                except governed_git.PublicationError as exc:
                    # Keep the real draft PR, but all later approvals still require
                    # a passing run. Operator may dispatch the exact branch manually.
                    result["ci_trigger"]={"status":"manual_required","detail":str(exc)[:400]}
        except Exception as exc:
            result=None
            error=str(exc)[:400] if isinstance(exc,governed_git.PublicationError) else "Publication failed; inspect the approved target configuration and retry"
        with tx() as c:
            current=get(c,ident)
            if current["state"]!="publishing" or current["publication"]!=publication:
                return
            if result:
                current["publication"]={**publication,**result,"status":"published","verified_at":time.time()}
                stage(current,"engineering")
                append(current,{"username":"github-worker","role":"system"},"Created or reconciled exact draft PR",result["url"])
            else:
                current["publication"]={**publication,"status":"failed","error":error}
                stage(current,"publish_failed")
                append(current,{"username":"github-worker","role":"system"},"GitHub publication failed; review blocked",error)
            current["audit"][-1]["publication"]=current["publication"]
            put(c,current)
    except Exception:
        # Database failures leave a recoverable publishing stage. No blind retry or merge.
        import logging
        logging.getLogger(__name__).exception("Governed publication worker interrupted")
    finally:
        with _PUBLISH_LOCK: _PUBLISH_WORKERS.discard(ident)


@router.post("/api/human-review/{ident}/publish",status_code=202)
def retry_publication(ident:str,body:Decision,request:Request):
    user=auth(request,True)
    ensure(user["role"]=="developer" and body.action=="retry" and not body.checks,"Developer publication retry required",403)
    with tx() as c:
        case=get(c,ident);check_version(case,body.version);require_actor(case,user)
        ensure(case["state"]=="publish_failed" and case.get("pr_target"),"No failed publication to retry")
        exact_validation(case)
        with _PUBLISH_LOCK:
            ensure(ident not in _PUBLISH_WORKERS,"Publication still active")
            _PUBLISH_WORKERS.add(ident)
        stage(case,"publishing")
        attempt=case["publication"].get("attempt",1)+1
        case["publication"]={"status":"publishing","revision":case["revision"],"digest":case["digest"],
                             "validation_job":case["validation_job"],"attempt":attempt}
        append(case,user,"Retrying exact draft PR publication",body.comment)
        put(c,case)
    threading.Thread(target=run_publication,args=(ident,),daemon=True).start()
    return summary(case)


@router.post("/api/human-review/{ident}/validate",status_code=202)
def validate(ident:str,body:Decision,request:Request):
    user=auth(request,True)
    ensure(user["role"]=="developer" and body.action=="validate","Developer validation required",403)
    ensure(not body.checks,"Validation submission is not a checklist approval",422)
    with codegen.LOCK:
        ensure(not any(j["status"] in {"running","delivering"} for j in codegen.JOBS.values()),"Another local job is active")
        with tx() as c:
            case=get(c,ident);check_version(case,body.version);require_actor(case,user)
            ensure(case["kind"]=="code" and case["state"]=="developer","Revision not ready")
            if governed(case): ensure(len(body.comment.strip())>=10,"Describe the developer handoff (at least 10 characters)",422)
            files=read_revision(c,case,case["revision"])["files"]
            checked_files(files)
            job_id=uuid.uuid4().hex
            root=codegen.ROOT/job_id
            root.mkdir(parents=True)
            try:
                for name,text in files.items():
                    path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(text.encode("utf-8"))
                cfg=case["config"]
                job={"id":job_id,"governed_lifecycle":governed(case),"human_review_id":ident,"human_revision":case["revision"],"status":"running","stage":"queued",
                     "started_at":time.time(),"live_log":"","events":[],"mode":cfg["mode"],"repository":cfg.get("repository",""),
                     "base_branch":cfg.get("base_branch","main"),"model":cfg.get("model") or "human-review",
                     "engine":"human-review","approval_id":case["approval_id"],"timeout_seconds":90,"engine_attempts":0}
                stage(case,"validating");case["validation_job"]=job_id;case["validation"]=None
                case.pop("publication",None)
                case["last_editor"]=user["username"]
                if governed(case):
                    case["decisions"]={"developer":decision_record(case,user,body,"developer")}
                append(case,user,"Submitted exact revision for isolated validation",body.comment)
                if governed(case): case["audit"][-1]["evidence"]=case["decisions"]["developer"]
                put(c,case)
                c.execute("INSERT INTO gates VALUES (?,?,?,?,0)",(job_id,ident,case["revision"],case["digest"]))
            except Exception:
                import shutil
                shutil.rmtree(root,ignore_errors=True)
                raise
        codegen.JOBS[job_id]=job
    codegen.archive(job)
    threading.Thread(target=run_validation,args=(case,job,files,user),daemon=True).start()
    return summary(case)


@router.post("/api/human-review/{ident}/decision")
def decision(ident:str,body:Decision,request:Request):
    user=auth(request,True)
    ci_evidence=None
    if body.action=="approve":
        with tx() as c:
            candidate=get(c,ident);check_version(candidate,body.version);require_actor(candidate,user)
        if candidate["kind"]!="code" and candidate.get("pr_target"):
            try: governed_git.guard_target(candidate["pr_target"])
            except governed_git.PublicationError as exc: raise HTTPException(409,str(exc)) from exc
        if candidate["kind"]=="code" and candidate.get("pr_target"):
            exact_validation(candidate)
            pub=candidate.get("publication",{})
            ensure(pub.get("status")=="published" and pub.get("digest")==candidate["digest"]
                   and pub.get("revision")==candidate["revision"] and pub.get("validation_job")==candidate["validation_job"],
                   "Exact validated revision must have a published draft PR first")
            try:
                if candidate["pr_target"].get("ci"):
                    ci_evidence=governed_ci.require_feature(candidate["pr_target"],pub)
                else:
                    governed_git.verify_publication(candidate["pr_target"],pub)
            except governed_git.PublicationError as exc: raise HTTPException(409,str(exc)) from exc
    with tx() as c:
        case=get(c,ident);check_version(case,body.version)
        ensure(not body.checks or (governed(case) and body.action=="approve"),"Checklist applies only to governed approval",422)
        if body.action=="escalate":
            ensure(user["role"]=="admin" and case.get("owner"),"Only admin may escalate open tasks",403)
            case["escalated"]=True
            append(case,user,"Escalated (local audit; no external notification)",body.comment)
        elif body.action=="reopen":
            ensure(user["role"]=="admin" and case["state"]=="approved" and not governed(case),"Only admin can reopen an approved archived legacy revision",403)
            child_id=case.get("validation_job")
            archived=codegen.archived(child_id) if child_id and child_id not in codegen.JOBS else None
            ensure(archived and archived["status"]=="passed","Only an undelivered archived passing revision can be reopened")
            c.execute("UPDATE gates SET allowed=0 WHERE job_id=?",(child_id,))
            stage(case,"developer");case["validation"]=None
            append(case,user,"Reopened saved revision after restart; fresh validation and approvals required",body.comment)
        elif body.action=="recover":
            ensure(user["role"]=="admin" and case["state"] in {"validating","publishing"},"Only interrupted validation or publication can be recovered",403)
            if case["state"]=="publishing":
                with _PUBLISH_LOCK: ensure(ident not in _PUBLISH_WORKERS,"Publication is still active")
                case["publication"].update(status="failed",error="Publication interrupted; retry reconciles GitHub state")
                stage(case,"publish_failed")
                append(case,user,"Recovered interrupted publication",body.comment)
                put(c,case)
                return summary(case)
            running=codegen.JOBS.get(case.get("validation_job"))
            ensure(not running or running["status"] not in {"running","delivering"},"Validation is still active")
            stage(case,"developer");case["validation"]=None
            if governed(case): case["decisions"]={}
            append(case,user,"Returned interrupted validation to developer",body.comment)
        else:
            require_actor(case,user)
            ensure(body.action in {"approve","return"},"Unsupported decision",422)
            if case["kind"]!="code":
                ensure(case["state"]=="pending","Task already decided")
                if governed(case) and body.action=="approve":
                    from .requirement_review import read
                    draft=read(case["draft_id"])
                    ensure(draft["state"] in {"pending","approved"} and draft_digest(draft["config"],draft["spec"])==case["draft_digest"],
                           "Requirement changed; create a new governed intake task")
                    check_attestations(case,body)
                    case["pm_decision"]=decision_record(case,user,body,"requirement")
                case["state"]="resolved" if body.action=="approve" else "returned"
                case["owner"]="";case["due"]=None
                append(case,user,"Draft gate decision recorded" if case.get("draft_id") else "Operational decision recorded (does not execute an external action)",body.comment)
                if governed(case) and body.action=="approve": case["audit"][-1]["evidence"]=case["pm_decision"]
            else:
                transitions=GOVERNED_NEXT if governed(case) else NEXT
                ensure(case["state"] in transitions or (case["state"]=="publish_failed" and body.action=="return"),"No review decision available at this stage")
                if body.action=="return":
                    stage(case,"developer");case["validation"]=None
                    if governed(case):
                        case["decisions"]={}
                        if case.get("publication"):
                            case["publication"].update(status="superseded")
                    append(case,user,"Returned for developer correction and revalidation",body.comment)
                    if case.get("publication"): case["audit"][-1]["publication"]=dict(case["publication"])
                else:
                    evidence=case.get("validation") or {}
                    ensure(evidence.get("digest")==case["digest"] and evidence.get("revision")==case["revision"]
                           and not evidence.get("error") and evidence.get("source_integrity")=="passed",
                           "Exact passing validation required")
                    ensure(user["username"]!=case.get("last_editor"),"Reviewer must differ from developer",403)
                    previous=case["state"]
                    if governed(case):
                        check_attestations(case,body)
                        if previous=="release":
                            required={"developer","engineering","qa","security","product_owner"}
                            ensure(set(case.get("decisions",{}))==required and all(
                                r["digest"]==case["digest"] and r["revision"]==case["revision"]
                                and r["validation_job"]==case["validation_job"] for r in case["decisions"].values()),
                                "Prior role approval evidence incomplete or stale")
                        if case.get("pr_target"):
                            case["publication"]["verified_at"]=time.time()
                            if previous=="release":
                                ensure(all(case["decisions"][r].get("publication",{}).get("commit")==case["publication"]["commit"]
                                           for r in ("engineering","qa","security","product_owner")),
                                       "Previous approvals are not bound to the current draft PR commit")
                        case["decisions"][previous]=decision_record(case,user,body,previous)
                        if ci_evidence is not None:
                            case["decisions"][previous]["ci"]=ci_evidence
                    stage(case,transitions[previous])
                    append(case,user,"Approved "+previous+" review",body.comment)
                    if governed(case): case["audit"][-1]["evidence"]=case["decisions"][previous]
                    if case["state"]=="approved" and not governed(case):
                        changed=c.execute("UPDATE gates SET allowed=1 WHERE job_id=? AND case_id=? AND revision=? AND digest=?",
                                          (case["validation_job"],ident,case["revision"],evidence["delivery_digest"]))
                        ensure(changed.rowcount==1,"Validation delivery gate unavailable")
        put(c,case)
    return summary(case)

 
def ci_case(c, ident, user):
    case=get(c,ident)
    ensure(can_read(case,user) and governed(case) and case["kind"]=="code", "CI evidence unavailable",403)
    target=case.get("pr_target") or {}
    pub=case.get("publication") or {}
    ensure(target.get("ci") and pub.get("status")=="published", "CI pilot requires exact published revision")
    exact_validation(case)
    ensure(pub.get("digest")==case["digest"] and pub.get("revision")==case["revision"]
           and pub.get("validation_job")==case["validation_job"],"CI source evidence is stale")
    return case


@router.get("/api/human-review/{ident}/ci")
def ci_status(ident:str,request:Request):
    user=auth(request)
    with tx() as c: case=ci_case(c,ident,user)
    try:
        result=governed_ci.status(case["pr_target"],case["publication"],case["state"]=="approved")
    except governed_git.PublicationError as exc:
        raise HTTPException(409,str(exc)) from exc
    result.update(version=case["version"],can_release=user["role"]=="release" and case["state"]=="approved"
                  and case["pr_target"]["ci"].get("merge") is True and os.getenv("DISHARI_GOVERNED_MERGE")=="1")
    return result


@router.post("/api/human-review/{ident}/ci-release")
def ci_release(ident:str,body:Decision,request:Request):
    user=auth(request,True)
    ensure(user["role"]=="release","Only the release reviewer can authorize GitHub merge",403)
    ensure(body.action in {"prepare","merge"} and not body.checks and len(body.comment.strip())>=10,
           "Explicit prepare or merge action and specific rationale required",422)
    # Serialize release operations in the local process; remote head SHA and protection
    # still guard against concurrent external changes. Never retry a remote write blindly.
    with _CI_RELEASE_LOCK:
        with tx() as c:
            case=ci_case(c,ident,user);check_version(case,body.version)
            ensure(case["state"]=="approved","All governed approvals must finish before release")
            roles={"developer","engineering","qa","security","product_owner","release"}
            evidence=case.get("decisions",{})
            ensure(set(evidence)==roles and all(r.get("digest")==case["digest"] and r.get("revision")==case["revision"]
                   and r.get("validation_job")==case["validation_job"] for r in evidence.values()),
                   "Role approvals are missing or stale")
            ensure(case.get("pm_decision") and all(evidence[r].get("ci",{}).get("commit")==case["publication"]["commit"]
                   and evidence[r]["ci"].get("status")=="passed" and evidence[r].get("publication",{}).get("commit")==case["publication"]["commit"]
                   for r in roles-{"developer"}),"Required CI-backed approvals missing")
            append(case,user,"Requested controlled GitHub "+body.action,body.comment)
            put(c,case)
        try: result=governed_ci.release(case["pr_target"],case["publication"],body.action)
        except governed_git.PublicationError as exc:
            with tx() as c:
                latest=get(c,ident);append(latest,user,"GitHub "+body.action+" blocked",str(exc)[:400]);put(c,latest)
            raise HTTPException(409,str(exc)) from exc
        with tx() as c:
            latest=get(c,ident)
            latest["ci_release"]=result
            append(latest,user,"Verified GitHub "+body.action,result.get("commit",result["state"]))
            put(c,latest)
        return result


@router.get("/api/human-review/{ident}/evidence")
def release_evidence(ident:str,request:Request):
    user=auth(request)
    with tx() as c:
        case=get(c,ident)
        ensure(can_read(case,user) and governed(case) and case["kind"]=="code", "Governed evidence unavailable",403)
        return {**summary(case),"release_ready":case["state"]=="approved",
                "requirement":case["requirement"],"criteria":case["criteria"],"pm_decision":case["pm_decision"],
                "digest":case["digest"],"validation":case.get("validation"),"decisions":case["decisions"],
                "audit":case["audit"],"pr_target":case.get("pr_target"),"publication":case.get("publication"),
                "ci_release":case.get("ci_release"),
                "boundary":"CI-backed release and artifact delivery; no runtime deployment." if (case.get("pr_target") or {}).get("ci") else "Draft PR only; no merge or deployment." if case.get("pr_target") else "Local release readiness; no Git push, merge or deployment performed."}


@router.post("/api/human-review/{ident}/learning")
def propose_learning(ident:str,body:Learning,request:Request):
    user=auth(request,True)
    ensure(user["role"]=="admin","Learning reviewer required",403)
    ensure(os.getenv("DISHARI_LEARNING_V06")=="1","Enable existing Learning Studio pilot first")
    from .learning_v06 import RULES
    from .learning_api_v06 import store
    ensure(body.category in RULES,"Choose a supported skill mapping",422)
    with tx() as c:
        case=get(c,ident);check_version(case,body.version)
        ensure(case["kind"]=="code" and case["state"]=="approved" and case["revision"]>0 and not case.get("learning_candidate"),
               "Approved changed revision and no existing candidate required")
        try: candidate=store().propose(body.category)
        except ValueError as e: raise HTTPException(409,str(e)) from e
        case["learning_candidate"]=candidate
        append(case,user,"Created learning candidate "+str(candidate)+"; separate existing skill approval required",body.comment)
        put(c,case)
    return {"candidate":candidate,"review":summary(case),"published":False}

