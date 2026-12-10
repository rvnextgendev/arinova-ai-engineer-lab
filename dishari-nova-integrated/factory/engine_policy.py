"""Local engine policy; no external dependencies."""
import os

ENGINES = ("aider", "openhands", "direct", "opencode")

def image(engine, default):
    return {"aider": os.getenv("DISHARI_AIDER_IMAGE","arinova-aider-worker"),
            "opencode": os.getenv("DISHARI_OPENCODE_IMAGE","arinova-opencode-worker")}.get(engine,default)

def order(primary, mode, fallback=True):
    if primary == "auto":
        primary = "aider" if mode == "existing" else "direct"
    if primary not in ENGINES or (primary == "direct" and mode == "existing"):
        raise ValueError("Unsupported engine for project mode")
    return [primary] + ([x for x in ENGINES if x != primary and not (x=="direct" and mode=="existing")] if fallback else [])
