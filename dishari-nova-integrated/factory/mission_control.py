"""Small read-only navigation snapshot. Does not execute, approve or deliver jobs."""
import math
import time
import re
import sqlite3
from contextlib import closing
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from . import codegen, requirement_review
from .observability_api import auth, role_identity

router = APIRouter(prefix="/api/mission-control")
ACTIVE = frozenset(("running", "queued", "pending", "delivering"))
ID = re.compile(r"[a-f0-9]{32}")


def number(value):
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def brief(job, now):
    """Never return source files, requirements, logs or raw event payloads."""
    start, end = number(job.get("started_at")), number(job.get("finished_at"))
    harness = job.get("harness") or {}
    # Limit to evidence explicitly reported by the harness.
    return {
        "id": job["id"], "repository": job.get("repository") or "Local project",
        "mode": job.get("mode"), "status": job.get("status"), "stage": job.get("stage"),
        "model": job.get("model"), "engine": job.get("engine"),
        "started_at": start, "finished_at": end,
        "elapsed_seconds": round(max(0, (end if end is not None else now) - start), 1) if start is not None else None,
        "approval_recorded": bool(job.get("approval_id")),
        "validation": harness.get("validation"),
        "acceptance": (harness.get("acceptance") or {}).get("status"),
        "archived": bool(job.get("archived")),
    }


@router.get("/summary")
def summary(request: Request, selected: str | None = None):
    auth(request)
    user = role_identity(request)
    if user is not None and user["role"] != "admin":
        raise HTTPException(403, "Admin job access required")
    if selected is not None and not ID.fullmatch(selected):
        raise HTTPException(400, "Invalid job ID")
    now = time.time()
    with codegen.LOCK:
        live = [brief(job, now) for job in codegen.JOBS.values()]
    active = sum(job["status"] in ACTIVE for job in live)
    live.sort(key=lambda j: (j["status"] not in ACTIVE, -(j["started_at"] or 0)))
    chosen = next((job for job in live if job["id"] == selected), None) if selected else None
    if selected and chosen is None:
        old = codegen.archived(selected)
        if old:
            chosen = brief(old, now)
    try:
        with closing(requirement_review.db()) as c:
            pending = c.execute("SELECT COUNT(*) FROM drafts WHERE state='pending'").fetchone()[0]
            approved = c.execute("SELECT COUNT(*) FROM drafts WHERE state='approved'").fetchone()[0]
    except (OSError, sqlite3.Error):
        pending = approved = None
    return JSONResponse({"active_jobs": active, "pending_approvals": pending,
                         "approved_drafts": approved, "session_jobs": live[:40],
                         "selected_job": chosen, "observed_at": now,
                         "scope": "Live local process jobs and persisted requirement draft counts; archived job history can be loaded separately."},
                        headers={"Cache-Control": "no-store"})
