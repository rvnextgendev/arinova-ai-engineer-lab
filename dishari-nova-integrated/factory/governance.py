"""V0.5 local governance pilot. Heuristics are not a security boundary."""
import os, re, sqlite3
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/governance")
PATTERNS = {
    "instruction_override": r"ignore (?:all |previous |prior )*(?:instructions|security rules)",
    "credential_literal": r"(?i)(?:password|api[_ -]?key|secret)\s*[:=]\s*['\"]?[^\s'\"]{8,}",
    "private_key": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
}
def inspect_text(text, stage="input"):
    if stage not in ("input", "output"):
        raise ValueError("invalid stage")
    findings = [name for name, pattern in PATTERNS.items()
                if re.search(pattern, text, re.I)]
    if len(text) > 100000:
        findings.append("size_limit")
    return {"allowed": not findings, "stage": stage, "findings": findings}

def enforce(text, stage):
    if os.getenv("DISHARI_GOVERNANCE_ENFORCE", "0") == "1":
        result = inspect_text(text, stage)
        if not result["allowed"]:
            raise HTTPException(422, detail=result)

class Check(BaseModel):
    text: str = Field(max_length=100000)
    stage: str = "input"

@router.post("/check")
def check(body: Check):
    if body.stage not in ("input", "output"):
        raise HTTPException(400, "Invalid stage")
    return inspect_text(body.text, body.stage)

def connect():
    path = os.getenv("DISHARI_LEARNING_DB", str(Path(__file__).parent / "learning.db"))
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS lessons (id INTEGER PRIMARY KEY, category TEXT NOT NULL, lesson TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0)")
    return c

class Lesson(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    lesson: str = Field(min_length=1, max_length=2000)

def local_only():
    if os.getenv("DISHARI_LOCAL_LEARNING", "0") != "1":
        raise HTTPException(403, "Local learning pilot disabled")

@router.post("/lessons")
def record(body: Lesson):
    local_only()
    if not inspect_text(body.lesson)["allowed"] or not inspect_text(body.category)["allowed"]:
        raise HTTPException(422, "Unsafe lesson")
    with connect() as c:
        cur = c.execute("INSERT INTO lessons(category,lesson) VALUES (?,?)", (body.category,body.lesson))
        return {"id":cur.lastrowid,"approved":False}

@router.post("/lessons/{lesson_id}/approve")
def approve(lesson_id: int):
    local_only()
    with connect() as c:
        if not c.execute("UPDATE lessons SET approved=1 WHERE id=?", (lesson_id,)).rowcount:
            raise HTTPException(404, "Lesson not found")
    return {"approved":True}

@router.get("/lessons")
def lessons(category: str = ""):
    local_only()
    with connect() as c:
        return [dict(r) for r in c.execute("SELECT * FROM lessons WHERE (?='' OR category=?) ORDER BY id DESC LIMIT 100",(category,category))]

def approved_lessons(category):
    with connect() as c:
        return [r["lesson"] for r in c.execute("SELECT lesson FROM lessons WHERE category=? AND approved=1 ORDER BY id DESC LIMIT 20",(category,))]
