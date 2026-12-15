"""Read-only, bounded repository inventory and conservative impact hints."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/intelligence")
ROOT = Path(__file__).resolve().parents[2]
EXT = {".py": "Python", ".cs": "C#", ".csproj": ".NET", ".ts": "TypeScript", ".js": "JavaScript", ".html": "HTML", ".sql": "SQL"}
LIMIT = 500

def inventory(root, generated=False):
    # Only tracked source files; never inspect .env, untracked data or Git internals.
    if generated:
        import os
        paths = []
        visited = 0
        for folder, dirs, names in os.walk(root, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in {"node_modules","bin","obj","generated","__pycache__","venv"} and not (Path(folder)/d).is_symlink())
            for name in sorted(names):
                visited += 1
                if visited > 10000:
                    raise ValueError("Generated workspace scan budget exceeded")
                if not name.startswith(".") and Path(name).suffix.lower() in EXT:
                    paths.append((Path(folder)/name).relative_to(root).as_posix())
            if len(paths) > LIMIT:
                break
    else:
        # Git must never inherit the MCP protocol stdin or write to its stdout.
        raw = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=True, timeout=10,
        ).stdout
        paths = sorted(set(raw.decode("utf-8", errors="replace").split("\0")))
    candidates = [p for p in paths if Path(p).suffix.lower() in EXT and not any(x in Path(p).parts for x in ("node_modules", "bin", "obj", ".venv", "generated"))]
    files, edges, skipped = [], [], []
    for name in candidates[:LIMIT]:
        p = root / name
        try:
            if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()) or p.stat().st_size > 250000:
                skipped.append(name)
                continue
            data = p.read_bytes()
            source = data.decode("utf-8-sig")
            files.append({"path": name, "language": EXT[p.suffix.lower()], "sha256": hashlib.sha256(data).hexdigest(), "lines": len(source.splitlines())})
            if p.suffix == ".py":
                for node in ast.walk(ast.parse(source)):
                    if isinstance(node, ast.Import):
                        edges.extend({"source": name, "target": a.name, "kind": "python import"} for a in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        edges.append({"source": name, "target": "." * node.level + (node.module or ""), "kind": "python import"})
            elif p.suffix == ".csproj":
                for node in ET.fromstring(source).iter():
                    kind = node.tag.split("}")[-1]
                    if kind in ("PackageReference", "ProjectReference") and node.get("Include"):
                        edges.append({"source": name, "target": node.get("Include"), "kind": kind, "version": node.get("Version")})
        except (OSError, UnicodeError, SyntaxError, ET.ParseError, ValueError):
            skipped.append(name)
    counts = {}
    for f in files:
        counts[f["language"]] = counts.get(f["language"], 0) + 1
    fingerprint = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return {"fingerprint": fingerprint, "files": files, "languages": counts, "dependencies": edges, "skipped": skipped, "truncated": len(candidates)>LIMIT, "scope": ("generated workspace source" if generated else "tracked working-tree source") + ", maximum 500 files"}

def impact(report, changed):
    known = {f["path"] for f in report["files"]}
    if changed not in known:
        raise ValueError("Choose an inventoried file")
    module = Path(changed).stem
    hints = sorted({e["source"] for e in report["dependencies"] if e["source"] != changed and (e["target"].split(".")[-1] == module or Path(e["target"].replace(chr(92), "/")).name == Path(changed).name)})
    return {"changed": changed, "potential_dependents": hints, "suggested_checks": ["Run regression tests", "Review API contracts", "Review dependency changes"], "confidence": "heuristic; not a complete call graph"}

@router.get("/dna")
def dna():
    try:
        return inventory(ROOT)
    except (OSError, subprocess.SubprocessError):
        raise HTTPException(503, "Git inventory unavailable")

class Change(BaseModel):
    path: str

@router.post("/impact")
def analyze(change: Change):
    try:
        return impact(dna(), change.path)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

from datetime import datetime, timezone
from uuid import uuid4
SNAPSHOTS = ROOT/"dishari-nova-integrated"/"logs"/"dna"

@router.post("/snapshots")
def save_snapshot():
    report = dna()
    key = uuid4().hex
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    report["id"] = key
    report["created"] = datetime.now(timezone.utc).isoformat()
    (SNAPSHOTS/(key+".json")).write_text(json.dumps(report), encoding="utf-8")
    return {"id":key,"fingerprint":report["fingerprint"]}

@router.get("/snapshots")
def snapshots():
    return [p.stem for p in sorted(SNAPSHOTS.glob("*.json"), key=lambda p:p.stat().st_mtime, reverse=True)[:100]]

def load_snapshot(key):
    import re
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise HTTPException(400,"Invalid snapshot ID")
    try:
        return json.loads((SNAPSHOTS/(key+".json")).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HTTPException(404,"Snapshot not found")

def compare_reports(old,new):
    a={f["path"]:f["sha256"] for f in old["files"]}
    b={f["path"]:f["sha256"] for f in new["files"]}
    return {"added":sorted(b.keys()-a.keys()),"removed":sorted(a.keys()-b.keys()),"modified":sorted(k for k in a.keys() & b.keys() if a[k]!=b[k]),"partial":bool(old.get("truncated") or new.get("truncated") or old.get("skipped") or new.get("skipped"))}

@router.get("/compare")
def compare(before:str,after:str):
    return compare_reports(load_snapshot(before),load_snapshot(after))
