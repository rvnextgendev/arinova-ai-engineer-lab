"""Persistent local requirement review. Approval binds the exact job configuration."""
import os, sqlite3, json, uuid, time
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ValidationError
from .rtf import RTF, COStar, RTCOEF, normalize, normalize_costar, normalize_rtcoef, spec_type, draft_timeout_seconds, FRAMEWORK_LABELS
from .review import authorize
from .governance import enforce

router = APIRouter(prefix="/api/requirement-review")

def db():
    path = Path(os.getenv("DISHARI_APPROVAL_DB", "requirement-approvals.db"))
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE IF NOT EXISTS drafts (id TEXT PRIMARY KEY, config TEXT NOT NULL, spec TEXT NOT NULL, version INTEGER NOT NULL, state TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS audit (id TEXT, version INTEGER, action TEXT, at REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS draft_model_routes (id TEXT PRIMARY KEY, route TEXT NOT NULL)")
    return c

def canonical(req):
    config = req.model_dump(exclude={"approval_id"})
    # Default RTF must preserve byte-for-byte canonical configuration of old drafts.
    if config.get("framework", "rtf") == "rtf":
        config.pop("framework", None)
    return json.dumps(config, sort_keys=True)

def auth(request):
    authorize(request)
    if request.method != "GET" and (request.headers.get("origin") != str(request.base_url).rstrip("/") or request.headers.get("X-Requirement-Review") != "1"):
        raise HTTPException(403, "Same-origin review required")

@router.post("/draft")
def draft(request: Request, config: dict):
    auth(request)
    from .codegen import Requirement, MODEL, validate_target
    try:
        req = Requirement.model_validate(config)
    except ValidationError as exc:
        raise HTTPException(422, "Invalid requirement configuration") from exc
    validate_target(req)
    req.normalize_rtf = True
    req.model = req.model or MODEL
    model_route = None
    if req.model == "auto":
        from .model_routing import resolve
        try:
            req.model, model_route = resolve(req.requirements, MODEL, req.fallback)
        except Exception as exc:
            raise HTTPException(503, "No eligible local model for the routing policy") from exc
    enforce(req.requirements, "input")
    ident = uuid.uuid4().hex
    from .cost_intelligence import correlate
    with correlate(approval_id=ident):
        label = FRAMEWORK_LABELS[req.framework]
        try:
            spec = {"rtf": normalize, "costar": normalize_costar, "rtcoef": normalize_rtcoef}[req.framework](req.requirements, req.model)
        except TimeoutError as exc:
            raise HTTPException(504, f"{label} draft generation timed out (Ollama timeout setting: "
                                f"{draft_timeout_seconds()} seconds). Check that Ollama is running and the "
                                "selected model is installed. Increase the draft timeout in Execution Settings "
                                "if needed, then click Generate requirement draft to retry. No new draft was saved.") from exc
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise HTTPException(503, f"{label} draft generation failed; verify the local model and retry. "
                                "No new draft was saved.") from exc
    enforce(spec.model_dump_json(), "output")
    with db() as c:
        c.execute("INSERT INTO drafts VALUES (?,?,?,?,?)", (ident, canonical(req), spec.model_dump_json(), 1, "pending"))
        c.execute("INSERT INTO audit VALUES (?,?,?,?)", (ident, 1, "draft", time.time()))
        if model_route:
            c.execute("INSERT INTO draft_model_routes VALUES (?,?)",(ident,json.dumps(model_route)))
    return read(ident)

def read(ident):
    with db() as c:
        row = c.execute("SELECT config,spec,version,state FROM drafts WHERE id=?", (ident,)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown draft")
        audit = c.execute("SELECT version,action,at FROM audit WHERE id=? ORDER BY rowid", (ident,)).fetchall()
        route = c.execute("SELECT route FROM draft_model_routes WHERE id=?",(ident,)).fetchone()
    return {"id":ident,"config":json.loads(row[0]),"spec":json.loads(row[1]),"version":row[2],"state":row[3],"audit":audit,
            "model_route":json.loads(route[0]) if route else None}

@router.get("/{ident}")
def get(ident: str, request: Request):
    auth(request)
    return read(ident)

class Decision(BaseModel):
    version: int
    spec: RTF | COStar | RTCOEF
    approve: bool = False

@router.post("/{ident}/decision")
def decision(ident: str, body: Decision, request: Request):
    auth(request)
    enforce(body.spec.model_dump_json(), "output")
    if body.approve and body.spec.clarifications:
        raise HTTPException(409, "Resolve clarifications before approval")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        saved = c.execute("SELECT config FROM drafts WHERE id=?", (ident,)).fetchone()
        if not saved:
            raise HTTPException(409, "Draft changed or already consumed")
        framework = json.loads(saved[0]).get("framework", "rtf")
        if type(body.spec) is not spec_type(framework):
            raise HTTPException(409, "Requirement framework is fixed for this draft; create a new draft to switch")
        state = "approved" if body.approve else "pending"
        result = c.execute("UPDATE drafts SET spec=?,version=version+1,state=? WHERE id=? AND version=? AND state IN ('pending','approved')", (body.spec.model_dump_json(),state,ident,body.version))
        if result.rowcount != 1:
            raise HTTPException(409, "Draft changed or already consumed")
        c.execute("INSERT INTO audit VALUES (?,?,?,?)",(ident,body.version+1,state,time.time()))
    return read(ident)

def consume(req, include_routing=False, include_lifecycle=False):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT config,spec,version,state FROM drafts WHERE id=?", (req.approval_id,)).fetchone()
        if not row or row[3] != "approved" or row[0] != canonical(req):
            raise HTTPException(409, "Exact approved requirement and configuration required")
        spec = spec_type(json.loads(row[0]).get("framework", "rtf")).model_validate_json(row[1])
        if spec.clarifications:
            raise HTTPException(409, "Unresolved clarifications")
        from .human_review import require_draft_gates
        governed = require_draft_gates(req.approval_id,json.loads(row[0]),json.loads(row[1]))
        c.execute("UPDATE drafts SET state='consumed' WHERE id=?", (req.approval_id,))
        c.execute("INSERT INTO audit VALUES (?,?,?,?)",(req.approval_id,row[2],"consumed",time.time()))
        route = c.execute("SELECT route FROM draft_model_routes WHERE id=?",(req.approval_id,)).fetchone() if include_routing else None
        if include_lifecycle:
            return spec.model_dump(),json.loads(route[0]) if route else None,governed
        return (spec.model_dump(),json.loads(route[0]) if route else None) if include_routing else spec.model_dump()
