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

def classify(message):
    message = message.lower()
    if message.startswith("workspace review validation failed:"):
        return "validation"
    for category, terms in (
        ("timeout", ("timed out", "timeout")),
        ("validation", ("output_truncated", "output_limit_exceeded", "invalid_structure", "incomplete_project", "invalid_python_syntax", "incomplete_stream", "context_budget_exceeded")),
        ("integrity", ("unsafe_output_path",)),
        ("baseline", ("baseline",)),
        ("integrity", ("original tests", "symbolic links", "deletions")),
        ("infrastructure", ("docker", "ollama", "github", "preflight", "provider_memory", "provider_http_error", "provider_model_unavailable", "provider_unavailable", "provider_error")),
        ("validation", ("unit tests", "compilation", "evaluation")),
    ):
        if any(term in message for term in terms):
            return category
    return "execution"

def preflight(model, image, mode, engine, run=None, fetch=None):
    import subprocess, json, urllib.request
    run = run or subprocess.run
    fetch = fetch or urllib.request.urlopen
    checks = {}
    def command(name, args):
        try:
            checks[name] = "passed" if run(args, capture_output=True, timeout=15).returncode == 0 else "failed"
        except (OSError, subprocess.TimeoutExpired):
            checks[name] = "failed"
    # Query only the server version: docker info can stall on Desktop plugins.
    # Keep the daemon gate fail-closed and allow one bounded startup retry.
    for attempt in range(2):
        try:
            result = run(["docker", "version", "--format", "{{.Server.Version}}"],
                         capture_output=True, timeout=30)
            if result.returncode == 0 and result.stdout.strip():
                checks["docker"] = "passed"
                break
            checks["docker"] = "failed"
        except (OSError, subprocess.TimeoutExpired):
            checks["docker"] = "failed"
    command("worker_image", ["docker", "image", "inspect", image])
    if mode != "local":
        command("github_auth", ["gh", "auth", "status"])
        command("git", ["git", "--version"])
    try:
        with fetch("http://127.0.0.1:11434/api/tags", timeout=5) as response:
            models = json.load(response)["models"]
        checks["ollama_model"] = "passed" if any(x.get("name")==model or x.get("name")==model+":latest" for x in models) else "failed"
    except (OSError, ValueError, KeyError):
        checks["ollama_model"] = "failed"
    return checks

