"""Local model discovery and opt-in routing; no inference during discovery."""
import json
import os
import re
import urllib.request
import time

def installed_models():
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    with urllib.request.urlopen(url + "/api/tags", timeout=5) as response:
        data = json.load(response)
    return sorted({m["name"] for m in data["models"] if isinstance(m.get("name"), str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}", m["name"])})

def choose_model(preferred, available):
    # Unknown models are not automatically approved for generation.
    approved = [preferred, "llama3.2:3b", "qwen2.5-coder:7b", "qwen2.5-coder:1.5b"]
    for model in approved:
        if model in available:
            return model
    raise ValueError("No approved generation model installed")

def probe(model):
    if model not in installed_models():
        raise ValueError("Model not installed")
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    payload = {"model": model, "prompt": "Reply only with OK.", "stream": False,
               "options": {"num_predict": 8, "temperature": 0}}
    req = urllib.request.Request(url + "/api/generate", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    start = time.monotonic()
    from factory.cost_intelligence import record_ollama
    result, outcome = {}, "failed"
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            result = json.load(response)
        outcome = "success"
    finally:
        record_ollama(model, "model_probe", result, (time.monotonic()-start)*1000, outcome)
    return {"model": model, "status": "passed" if result.get("done") and result.get("response","").strip() else "failed",
            "ms": round((time.monotonic()-start)*1000), "input_tokens": result.get("prompt_eval_count"),
            "output_tokens": result.get("eval_count")}
