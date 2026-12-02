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

def inventory(root):
    # Only tracked source files; never inspect .env, untracked data or Git internals.
    raw = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"], timeout=10)
    paths = sorted(set(raw.decode("utf-8", errors="replace").split("\0")))
    candidates = [p for p in paths if Path(p).suffix.lower() in EXT and not any(x in Path(p).parts for x in ("node_modules", "bin", "obj", ".venv", "generated"))]
    files, edges, skipped = [], [], []
    for name in candidates[:LIMIT]:
        p = root / name
        try:
            if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()) or p.stat().st_size > 250000:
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
    return {"fingerprint": fingerprint, "files": files, "languages": counts, "dependencies": edges, "skipped": skipped, "truncated": len(candidates)>LIMIT, "scope": "tracked working-tree source, maximum 500 files"}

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
