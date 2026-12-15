"""Attempt-boundary snapshots, not engine conversation checkpoints."""
import hashlib, json, os, re, time, uuid
from pathlib import Path

ALLOWED = {".py", ".md", ".txt", ".json", ".toml", ".cs", ".csproj", ".ts", ".html", ".css", ".sql"}
EXCLUDED = {"node_modules", "bin", "obj", "venv", "__pycache__", "dist", "build"}

def save(root, job, phase):
    root = Path(root).resolve()
    if not re.fullmatch(r"[a-f0-9]{32}", job["id"]):
        raise ValueError("Invalid job id")
    dest = root.parent / "checkpoints" / job["id"] / uuid.uuid4().hex
    dest.mkdir(parents=True)
    files = {}
    total = 0
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in EXCLUDED and not (Path(folder)/d).is_symlink())
        for name in sorted(names):
            p = Path(folder)/name
            if name.startswith(".") or p.is_symlink() or not p.is_file() or p.suffix.lower() not in ALLOWED or not p.resolve().is_relative_to(root):
                continue
            if any(word in name.lower() for word in ("secret", "credential", "password", "token", "appsettings")):
                continue
            if p.stat().st_size > 1000000 or len(files) >= 500:
                raise ValueError("Checkpoint file limit exceeded")
            data = p.read_bytes()
            total += len(data)
            if total > 20000000:
                raise ValueError("Checkpoint byte limit exceeded")
            rel = p.relative_to(root)
            out = dest / "files" / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            files[rel.as_posix()] = hashlib.sha256(data).hexdigest()
    record = {"id":dest.name,"phase":phase,"at":time.time(),"engine":job.get("active_engine",job.get("engine")),"attempts":job.get("engine_attempts",0),"files":files,"validated":phase=="evaluation_passed"}
    (dest/"manifest.json").write_text(json.dumps(record),encoding="utf-8")
    return record

def handoff(record):
    return "\nRecovery context: existing workspace contains partial work. Inspect and preserve correct files; repair only incomplete or failing work. Snapshot is not proof of correctness. Files: " + json.dumps(list(record["files"])[:80])[:4000]
