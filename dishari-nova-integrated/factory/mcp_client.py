"""Real MCP stdio smoke client. No direct calls to repository tools."""
import asyncio
import json
import sys
import time
from pathlib import Path

async def validate(path=None, root=None, task='', on_event=None, generated=False):
    started = time.monotonic()
    evidence = {"transport": "stdio", "status": "failed", "steps": []}
    def notify(name, status, **details):
        if on_event:
            on_event(name, status, details)
    def record(name, start, **details):
        step = {"step": name, "ms": round((time.monotonic()-start)*1000, 2), **details}
        evidence["steps"].append(step)
        notify(name, "passed", ms=step["ms"], **details)
    def unpack(result):
        if result.isError:
            raise RuntimeError("MCP tool returned an error: " + " ".join(str(c.text) for c in result.content if c.type == "text")[:300])
        data = getattr(result, "structuredContent", None)
        if data is None:
            data = json.loads(next(c.text for c in result.content if c.type == "text"))
        if not isinstance(data, dict):
            raise ValueError("Unexpected MCP response")
        return data
    active = 'initialize'
    try:
        notify(active, 'running')
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async with asyncio.timeout(90):
            params = StdioServerParameters(command=sys.executable, args=["-m", "factory.orchestration"] + ([str(Path(root).resolve())] if root else []) + (["--generated"] if root and generated else []),
                cwd=str(Path(__file__).resolve().parents[1]), env={"PATH": __import__("os").environ.get("PATH", "")})
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    t = time.monotonic()
                    await session.initialize()
                    record("initialize", t)
                    active = "tools/list"
                    notify(active, "running")
                    t = time.monotonic()
                    names = [tool.name for tool in (await session.list_tools()).tools]
                    record("tools/list", t, tools=names)
                    if not {"repository_inventory", "change_impact"}.issubset(names):
                        raise RuntimeError("Required MCP tools missing")
                    active = "repository_inventory"
                    notify(active, "running")
                    t = time.monotonic()
                    report = unpack(await session.call_tool("repository_inventory", arguments={}))
                    files = [f["path"] for f in report["files"]]
                    if not files or not report.get("fingerprint"):
                        raise ValueError("Empty or invalid repository inventory")
                    record("repository_inventory", t, file_count=len(files), languages=report["languages"],
                           fingerprint=report["fingerprint"], scope=report["scope"], truncated=report["truncated"], skipped_count=len(report["skipped"]))
                    evidence["files"] = files[:80]
                    words = set(__import__("re").findall(r"[a-z]{3,}", task.lower()))
                    ranked = sorted(files, key=lambda f: -sum(w in f.lower() for w in words))
                    selected = path or (ranked[0] if words else None) or next((f for f in files if f.endswith("/factory/app.py")), files[0])
                    if selected not in files:
                        raise ValueError("Select an inventoried repository path")
                    active = "change_impact"
                    notify(active, "running", path=selected)
                    t = time.monotonic()
                    result = unpack(await session.call_tool("change_impact", arguments={"path": selected}))
                    if result.get("changed") != selected or not isinstance(result.get("potential_dependents"), list):
                        raise ValueError("Invalid impact response")
                    record("change_impact", t, result=result)
        evidence["status"] = "passed"
    except Exception as exc:
        def describe(error):
            if isinstance(error, BaseExceptionGroup):
                return "; ".join(describe(child) for child in error.exceptions)
            return type(error).__name__ + ": " + str(error)
        evidence["error"] = describe(exc)[:600]
        notify(active, "failed", error=evidence["error"])
    evidence["elapsed_ms"] = round((time.monotonic()-started)*1000, 2)
    return evidence

if __name__ == "__main__":
    result = asyncio.run(validate(sys.argv[1] if len(sys.argv)>1 else None))
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["status"] == "passed" else 1)
