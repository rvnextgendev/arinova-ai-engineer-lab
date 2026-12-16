"""Local review telemetry: metadata only, bounded persistent history."""
import os, sqlite3, time, uuid, asyncio
from pathlib import Path
from contextlib import closing
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from factory.review import authorize
from factory.control import health
router=APIRouter()
def db():
    c=sqlite3.connect(os.getenv("DISHARI_EVENTS_DB",str(Path(__file__).parent.parent/"review-events.db")),timeout=5)
    c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, name TEXT, status TEXT, ms REAL, run_id TEXT)")
    return c
def emit(kind,name,status,ms=0,run_id=""):
    with closing(db()) as c, c:
        c.execute("INSERT INTO events(ts,kind,name,status,ms,run_id) VALUES(?,?,?,?,?,?)",(time.time(),kind,name,status,ms,run_id))
        c.execute("DELETE FROM events WHERE id <= (SELECT MAX(id)-10000 FROM events)")
    if status != "START":
        from factory.observability_export import submit
        # Old event types with arbitrary content are deliberately excluded by submit().
        submit(kind, name, status, ms, run_id, root=kind in ("request", "codegen"),
               parent=kind in ("engine_attempt", "phase", "evaluation"))
def read(after=0):
    with closing(db()) as c:
        c.row_factory=sqlite3.Row
        return [dict(r) for r in c.execute("SELECT * FROM events WHERE id>? ORDER BY id LIMIT 500",(after,))]
def request_feature(path):
    # Static categories only; never log a user-controlled URL segment.
    groups = {
        "/api/requirement-review":"requirement_review", "/api/codegen":"codegen",
        "/api/rag":"advanced_rag", "/api/ask":"rag_answer", "/api/agents":"agent_plan",
        "/api/orchestration":"orchestration", "/api/model-intelligence":"model_intelligence",
        "/api/github":"github", "/api/enterprise":"enterprise", "/api/skill":"skills",
        "/api/review":"review", "/api/learning":"learning", "/api/failure":"failure",
        "/api/studio":"studio", "/api/upload":"document_index", "/api/demo-auth":"auth",
        "/api/health":"health", "/api/providers":"providers", "/api/cost-intelligence":"observability",
    }
    return next((value for prefix,value in groups.items() if path.startswith(prefix)), "other_api")

async def observe(request,call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    from factory.cost_intelligence import correlate
    run=uuid.uuid4().hex
    feature=request_feature(request.url.path)
    monitoring = os.getenv("DISHARI_REVIEW_MODE") == "1" or os.getenv("DISHARI_MONITORING") == "1"
    monitoring = monitoring and not request.url.path.startswith(("/api/events", "/api/cost-intelligence"))
    name=request.method+" "+feature
    start=time.monotonic()
    with correlate(request_id=run, feature=feature):
        if monitoring:
            try: await asyncio.to_thread(emit,"request",name,"START",0,run)
            except Exception: pass
        try:
            response=await call_next(request)
        except Exception:
            if monitoring:
                try: await asyncio.to_thread(emit,"request",name,"ERROR",round((time.monotonic()-start)*1000,2),run)
                except Exception: pass
            raise
        if monitoring:
            # Route templates are safe; raw URLs and query strings are not.
            route=getattr(request.scope.get("route"), "path", None)
            if route and route.startswith("/api/"):
                name=request.method+" "+route
            try: await asyncio.to_thread(emit,"request",name,str(response.status_code),round((time.monotonic()-start)*1000,2),run)
            except Exception: pass
        return response
@router.get("/api/events/history")
def history(request:Request,after:int=0):
    authorize(request)
    return read(max(0,after))
@router.get("/api/events/stream")
async def stream(request:Request,after:int=0):
    authorize(request)
    async def generate():
        import json
        cursor=max(0,after)
        last=0
        while not await request.is_disconnected():
            if time.monotonic()-last>=10:
                snapshot=await asyncio.to_thread(health)
                for name,status in snapshot.items():
                    await asyncio.to_thread(emit,"health",name,status)
                last=time.monotonic()
            for row in await asyncio.to_thread(read,cursor):
                cursor=row["id"]
                yield "id: "+str(cursor)+"\ndata: "+json.dumps(row)+"\n\n"
            await asyncio.sleep(2)
    return StreamingResponse(generate(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@router.get("/observability",response_class=HTMLResponse)
def page(request:Request):
    authorize(request)
    return (Path(__file__).parent.parent/"docs"/"Observability_Studio.html").read_text(encoding="utf-8")

def metrics_summary():
    """Aggregate retained real evidence; no inferred test counts or security certification."""
    with closing(db()) as c:
        rows = c.execute("SELECT kind,status,COUNT(*),AVG(ms) FROM events WHERE kind IN ('codegen','evaluation','test') GROUP BY kind,status").fetchall()
    groups = {}
    for kind,status,count,mean in rows:
        groups.setdefault(kind,{})[status] = {"count":count,"mean_ms":round(mean,2) if mean is not None else None}
    def rate(kind, good, bad):
        counts = groups.get(kind,{})
        passed = counts.get(good,{}).get("count",0)
        failed = counts.get(bad,{}).get("count",0)
        return {"passed":passed,"failed":failed,"rate_pct":round(100*passed/(passed+failed),2) if passed+failed else None}
    return {"scope":"retained local telemetry (maximum 10000 events)",
            "codegen":rate("codegen","passed","failed"),
            "evaluation":rate("evaluation","passed","failed"),
            "review_checks":rate("test","PASS","FAIL"),
            "breakdown":groups}

@router.get("/api/events/metrics")
def metrics(request: Request):
    authorize(request)
    return metrics_summary()
