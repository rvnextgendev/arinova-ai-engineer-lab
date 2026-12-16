"""Persistent, metadata-only usage ledger. Counts come from providers, never prompts."""
import contextvars
import json
import logging
import math
import os
import re
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

log = logging.getLogger(__name__)
_context = contextvars.ContextVar("nova_usage_context", default={})
write_failures = 0


def connect():
    path = Path(os.getenv("DISHARI_COST_DB", str(Path.home()/".dishari-nova"/"cost.db")))
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=5)
    c.row_factory = sqlite3.Row
    c.executescript("""
        CREATE TABLE IF NOT EXISTS prices (
            id INTEGER PRIMARY KEY, at REAL NOT NULL, provider TEXT NOT NULL,
            model TEXT NOT NULL, input_rate TEXT NOT NULL, output_rate TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS prices_lookup ON prices(provider, model, id);
        CREATE TABLE IF NOT EXISTS usage (
            id TEXT PRIMARY KEY, at REAL NOT NULL, request_id TEXT, job_id TEXT,
            approval_id TEXT, provider TEXT NOT NULL, model TEXT NOT NULL,
            feature TEXT NOT NULL, engine TEXT NOT NULL, input_tokens INTEGER,
            output_tokens INTEGER, elapsed_ms REAL NOT NULL, outcome TEXT NOT NULL,
            source TEXT NOT NULL, price_id INTEGER, input_rate TEXT, output_rate TEXT,
            cost_usd REAL);
        CREATE INDEX IF NOT EXISTS usage_job ON usage(job_id);
        CREATE INDEX IF NOT EXISTS usage_approval ON usage(approval_id);
        CREATE INDEX IF NOT EXISTS usage_time ON usage(at);
        CREATE TABLE IF NOT EXISTS budget (
            id INTEGER PRIMARY KEY CHECK(id=1), monthly_usd TEXT NOT NULL);
    """)
    return c


def enabled():
    return os.getenv("DISHARI_COST_TRACKING", "1") != "0"


def identifier(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{32}", value) else None


def label(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,199}", value) else "unknown"


@contextmanager
def correlate(**values):
    token = _context.set({**_context.get(), **values})
    try:
        yield
    finally:
        _context.reset(token)


def context():
    return _context.get().copy()


def price(c, provider, model):
    row = c.execute("SELECT * FROM prices WHERE provider=? AND model=? ORDER BY id DESC LIMIT 1",
                    (provider, model)).fetchone()
    if row:
        return row["id"], row["input_rate"], row["output_rate"]
    # A provider name does not prove billing terms (including Ollama cloud).
    return None, None, None


def set_price(provider, model, input_rate, output_rate):
    if label(provider) != provider or label(model) != model:
        raise ValueError("Invalid provider/model")
    values = [Decimal(str(x)) for x in (input_rate, output_rate)]
    if any(not x.is_finite() or not 0 <= x <= 100000 for x in values):
        raise ValueError("Rates must be finite USD per million tokens (0–100000)")
    with closing(connect()) as c, c:
        c.execute("INSERT INTO prices(at,provider,model,input_rate,output_rate) VALUES(?,?,?,?,?)",
                  (time.time(), provider, model, *map(str, values)))


def pricing():
    with closing(connect()) as c:
        return [dict(r) for r in c.execute("""SELECT p.* FROM prices p JOIN
            (SELECT MAX(id) id FROM prices GROUP BY provider,model) latest ON p.id=latest.id
            ORDER BY provider,model""")]


def set_budget(monthly_usd):
    amount = Decimal(str(monthly_usd))
    if not amount.is_finite() or not 0 < amount <= 10000000:
        raise ValueError("Budget must be positive finite USD")
    with closing(connect()) as c, c:
        c.execute("INSERT OR REPLACE INTO budget VALUES(1,?)", (str(amount),))


def count(value):
    # bool is an int in Python, but is not a valid provider counter.
    return value if type(value) is int and 0 <= value <= 10**12 else None


def record(provider, model, feature, input_tokens, output_tokens, elapsed_ms,
           outcome="success", source="provider_response", engine="host", event_id=None, **ids):
    """Reusable provider adapter. Unobserved counts/costs remain NULL.
    Call once per actual provider operation, not per UI refresh or completed job.
    event_id is optional idempotency key for trusted worker replay.
    """
    global write_failures
    if not enabled():
        return
    context_ids = {**context(), **ids}
    provider, model, feature, engine = map(label, (provider, model, feature, engine))
    inp, out = count(input_tokens), count(output_tokens)
    try:
        elapsed = float(elapsed_ms)
        if not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError("Invalid duration")
        with closing(connect()) as c, c:
            version, ir, orate = price(c, provider, model)
            cost = None
            if inp is not None and out is not None and ir is not None and orate is not None:
                cost = float((Decimal(inp)*Decimal(ir)+Decimal(out)*Decimal(orate))/Decimal(1000000))
            inserted = c.execute("""INSERT OR IGNORE INTO usage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (event_id or uuid.uuid4().hex, time.time(),
                       *(identifier(context_ids.get(k)) for k in ("request_id","job_id","approval_id")),
                       provider, model, feature, engine, inp, out, elapsed,
                       label(outcome), label(source), version, ir, orate, cost)).rowcount
        if not inserted:
            return
        # Best effort; only metadata, no prompts or raw output.
        from .observability_export import submit
        trace_id = context_ids.get("job_id") or context_ids.get("request_id")
        submit("provider", feature + ":" + engine, outcome, elapsed, trace_id, parent=bool(trace_id))
        # Export failures must never change the provider response or execution outcome.
    except Exception:
        write_failures += 1
        log.warning("Usage ledger write failed", exc_info=False)


def record_ollama(model, feature, response, elapsed_ms, outcome="success", *, embedding=False, **kwargs):
    """Use Ollama's response counters. Embedding has no generated completion."""
    response = response if isinstance(response, dict) else {}
    record("ollama", model, feature, response.get("prompt_eval_count"),
           0 if embedding and count(response.get("prompt_eval_count")) is not None else response.get("eval_count"),
           elapsed_ms, outcome, **kwargs)


def record_openai_compatible(provider, model, feature, response, elapsed_ms, outcome="success", **kwargs):
    """Adapter for future OpenAI-compatible providers (e.g. Groq).
    Only trusted response usage metadata is accepted; absent usage remains unknown.
    """
    usage = response.get("usage") if isinstance(response, dict) else {}
    usage = usage if isinstance(usage, dict) else {}
    record(provider, model, feature, usage.get("prompt_tokens"), usage.get("completion_tokens"),
           elapsed_ms, outcome, **kwargs)

_AGG = """COUNT(*) calls, COUNT(input_tokens) input_known_calls,
    COUNT(output_tokens) output_known_calls, SUM(input_tokens) input_tokens,
    SUM(output_tokens) output_tokens, COUNT(cost_usd) priced_calls,
    SUM(cost_usd) known_cost_usd, AVG(elapsed_ms) mean_ms,
    SUM(CASE WHEN outcome='success' THEN 1 ELSE 0 END) successful_calls"""


def aggregate(c, clause="", params=(), group=""):
    rows = c.execute(f"SELECT {group + ',' if group else ''}{_AGG} FROM usage {clause}"
                     + (f" GROUP BY {group}" if group else ""), params)
    return [decorate(dict(row)) for row in rows]


def decorate(row):
    row["unpriced_calls"] = row["calls"] - row["priced_calls"]
    row["complete"] = row["calls"] > 0 and row["unpriced_calls"] == 0
    row["successful_calls"] = row["successful_calls"] or 0
    return row


def month_start():
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def summary():
    with closing(connect()) as c:
        total = aggregate(c)[0]
        monthly = aggregate(c, "WHERE at>=?", (month_start(),))[0]
        limit = c.execute("SELECT monthly_usd FROM budget WHERE id=1").fetchone()
        budget = float(limit[0]) if limit else None
        known = monthly["known_cost_usd"]
        state = ("not_configured" if budget is None else
                 "threshold_reached" if known is not None and known >= budget else
                 "incomplete" if not monthly["complete"] else "below_threshold")
        return {"scope": "Recorded operations only; USD at saved rates, not provider invoices; compute cost not measured",
                "enabled": enabled(), "write_failures_this_process": write_failures,
                "totals": total, "month": monthly,
                "budget": {"monthly_usd": budget, "status": state, "period": "UTC calendar month"},
                "by_model": aggregate(c, group="provider,model"),
                "by_feature": aggregate(c, group="feature,engine"),
                "recent": [dict(r) for r in c.execute("SELECT * FROM usage ORDER BY at DESC LIMIT 100")]}


def job_summary(job_id, approval_id=None):
    if not identifier(job_id):
        raise ValueError("Invalid job ID")
    # Include draft inference once, even when a job has no provider calls.
    where, params = "WHERE job_id=?", [job_id]
    if identifier(approval_id):
        where += " OR (approval_id=? AND job_id IS NULL)"
        params.append(approval_id)
    with closing(connect()) as c:
        return {"job_id": job_id, "approval_id": approval_id, **aggregate(c, where, params)[0],
                "operations": [dict(r) for r in c.execute(f"SELECT * FROM usage {where} ORDER BY at", params)]}


def record_worker_log(output, nonce, job, elapsed_ms, interrupted=False):
    """Only the trusted direct worker receives the nonce. Parse bounded metadata,
    never source text or generated stdout as a usage claim from autonomous engines."""
    prefix = "NOVA_USAGE_" + nonce + " "
    starts, ends = set(), {}
    context_refused = False
    diagnostic_prefix = ("NOVA_DIRECT_" + nonce + " ").encode()
    # The only supported direct worker performs at most two requests.
    output.seek(0)
    for line in output:
        if len(line)<=1024 and line.startswith(diagnostic_prefix):
            try:
                context_refused |= json.loads(line[len(diagnostic_prefix):]).get("status")=="context_budget_exceeded"
            except (ValueError,AttributeError):
                pass
        if len(line) > 1024 or not line.startswith(prefix.encode()):
            continue
        try:
            item = json.loads(line[len(prefix):])
            attempt = item["attempt"]
            if type(attempt) is not int or attempt not in (1, 2):
                continue
            if item["state"] == "start":
                starts.add(attempt)
            elif item["state"] == "end" and attempt in starts:
                ends.setdefault(attempt, item)
        except (ValueError, KeyError, TypeError):
            continue
    if not starts:
        if context_refused:
            return
        record("ollama", job["model"], "codegen", None, None, elapsed_ms,
               "unknown", "worker_usage_unavailable", engine="direct", job_id=job["id"])
        return
    for attempt in sorted(starts):
        item = ends.get(attempt)
        if item:
            ms = item.get("ms")
            if not isinstance(ms, (int, float)) or not math.isfinite(ms) or not 0 <= ms <= elapsed_ms + 1000:
                ms = elapsed_ms
            record_ollama(job["model"], "codegen", item, ms,
                          "success" if item.get("ok") is True else "failed",
                          source="direct_worker_response", engine="direct", job_id=job["id"])
        else:
            record("ollama", job["model"], "codegen", None, None, elapsed_ms,
                   "interrupted" if interrupted else "unknown", "worker_usage_unavailable",
                   engine="direct", job_id=job["id"])
