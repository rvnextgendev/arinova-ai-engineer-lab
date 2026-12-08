"""Small deterministic engineering harness for the local Python pipeline."""
import hashlib

def inventory(root):
    result = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        if path.is_symlink():
            raise RuntimeError("Harness rejects symbolic links")
        if path.is_file():
            if path.stat().st_size > 10_000_000:
                raise RuntimeError("Harness file size limit exceeded")
            result[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result

def discover(files):
    names = set(files)
    return {
        "python": any(n.endswith(".py") for n in names),
        "manifests": sorted(n for n in names if n.rsplit("/",1)[-1] in
                            {"pyproject.toml","requirements.txt","package.json","AGENTS.md","README.md"}
                            or n.endswith(".csproj")),
        "test_files": sorted(n for n in names if n.rsplit("/",1)[-1].startswith("test") and n.endswith(".py")),
    }

def changes(before, after):
    return {"added": sorted(after.keys()-before.keys()),
            "deleted": sorted(before.keys()-after.keys()),
            "modified": sorted(n for n in before.keys() & after.keys() if before[n]!=after[n])}

def protect(before, after, tests):
    altered = [n for n in tests if before[n] != after.get(n)]
    if altered:
        raise RuntimeError("Original tests changed or removed: " + ", ".join(altered))
    delta = changes(before, after)
    if delta["deleted"]:
        raise RuntimeError("Existing file deletions are unsupported by delivery")
    return delta
