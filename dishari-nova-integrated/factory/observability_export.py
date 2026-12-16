"""Optional localhost-only Prometheus and OTLP export. Never export prompts or raw logs."""
import json
import logging
import os
import queue
import threading
import time
import urllib.request
import uuid
import re

log = logging.getLogger(__name__)
_pending = queue.Queue(maxsize=2000)
_stop = threading.Event()
_thread = None
_state = {"last_metrics_push": None, "last_otlp_push": None, "metrics_error": None,
          "otlp_error": None, "dropped_events": 0}


def enabled():
    return os.getenv("DISHARI_MONITORING") == "1"


def status():
    return {"enabled": enabled(), **_state, "queued": _pending.qsize()}


def _attribute(key, value):
    return {"key": key, "value": {"stringValue": str(value)}}


def submit(kind, name, outcome, ms, trace_id=None, root=False, parent=False):
    """Nonblocking metadata only. IDs are trace attributes, not metric labels."""
    if not enabled():
        return
    if kind not in {"request", "codegen", "evaluation", "test", "phase", "engine_attempt", "provider", "health"}:
        return
    if not isinstance(name, str) or len(name) > 240 or not re.fullmatch(r"[A-Za-z0-9_./:{} -]+", name):
        name = "other"
    if not isinstance(outcome, str) or not re.fullmatch(r"[A-Za-z0-9_ -]{1,40}", outcome):
        outcome = "unknown"
    correlated = isinstance(trace_id, str) and re.fullmatch(r"[a-f0-9]{32}", trace_id)
    trace_id = trace_id if correlated else uuid.uuid4().hex
    now = time.time_ns()
    try:
        duration = max(0, int(float(ms)*1000000))
    except (ValueError, TypeError, OverflowError):
        duration = 0
    meta = [_attribute("nova.kind",kind), _attribute("nova.outcome",outcome)]
    sid = trace_id[:16] if root else uuid.uuid4().hex[:16]
    span = {"traceId": trace_id, "spanId": sid, "name": kind + ":" + name, "kind": 1,
            "startTimeUnixNano": str(max(0,now-duration)), "endTimeUnixNano": str(now),
            "attributes": meta,
            "status": {"code": 2 if outcome.lower() in {"error","failed","fail","cancelled"} or outcome.startswith("5") else 0}}
    if parent and correlated:
        span["parentSpanId"] = trace_id[:16]
    event = {"timeUnixNano": str(now), "observedTimeUnixNano": str(now), "severityNumber": 9,
             "body": {"stringValue": kind + " " + name + " " + outcome},
             "attributes": [*meta, _attribute("nova.trace_id",trace_id)],
             "traceId": trace_id, "spanId": sid}
    try:
        _pending.put_nowait((span, event))
    except queue.Full:
        _state["dropped_events"] += 1


def _send(url, payload, content_type, method="POST"):
    # Fixed loopback URLs; disable environment proxies and redirects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    req = urllib.request.Request(url, data=payload, method=method,
                                 headers={"Content-Type":content_type})
    with opener.open(req, timeout=3) as response:
        response.read(1024)


def _otlp(items):
    resource = {"attributes":[_attribute("service.name","dishari-nova")]}
    scope = {"name":"dishari-nova"}
    spans = {"resourceSpans":[{"resource":resource,"scopeSpans":[{"scope":scope,"spans":[x[0] for x in items]}]}]}
    logs = {"resourceLogs":[{"resource":resource,"scopeLogs":[{"scope":scope,"logRecords":[x[1] for x in items]}]}]}
    for path, body in (("traces",spans),("logs",logs)):
        _send("http://127.0.0.1:4318/v1/"+path, json.dumps(body).encode(), "application/json")


def prometheus_text():
    """Snapshot gauges (retained history), not monotonic counters."""
    from .cost_intelligence import connect, aggregate, month_start, write_failures
    from .telemetry import db
    from contextlib import closing
    lines = []
    def metric(name, value, labels=""):
        if value is None:
            return
        lines.append(f"nova_{name}{labels} {value}")
    with closing(connect()) as c:
        total = aggregate(c)[0]
        month = aggregate(c, "WHERE at>=?", (month_start(),))[0]
        limit = c.execute("SELECT monthly_usd FROM budget WHERE id=1").fetchone()
        metric("monthly_budget_usd", float(limit[0]) if limit else None)
        for field in ("calls","input_tokens","output_tokens","priced_calls","unpriced_calls","known_cost_usd"):
            metric("usage_"+field,total[field])
        metric("monthly_known_cost_usd",month["known_cost_usd"])
        metric("monthly_unpriced_calls",month["unpriced_calls"])
    with closing(db()) as c:
        # No URL, repo, user, model, job ID or other unbounded labels.
        for kind, outcome, calls, avg in c.execute("""SELECT kind,status,COUNT(*),AVG(ms) FROM events
            WHERE kind IN ('codegen','evaluation','test','engine_attempt','phase','request')
            AND status!='START' GROUP BY kind,status"""):
            if re.fullmatch(r"[A-Za-z0-9_ -]{1,40}",outcome):
                tag = '{kind="'+kind+'",outcome="'+outcome+'"}'
                metric("retained_events",calls,tag)
                metric("retained_mean_ms",avg,tag)
        for name, outcome, at in c.execute("""SELECT e.name,e.status,e.ts FROM events e JOIN
            (SELECT MAX(id) id FROM events WHERE kind='health' GROUP BY name) latest ON e.id=latest.id"""):
            if re.fullmatch(r"[a-z0-9_]{1,50}", name) and re.fullmatch(r"[A-Za-z0-9_ -]{1,40}",outcome):
                tag = '{dependency="'+name+'",state="'+outcome+'"}'
                metric("dependency_observed_at_seconds",at,tag)
    metric("ledger_write_failures",write_failures)
    metric("export_dropped_events",_state["dropped_events"])
    return "\n".join(lines)+"\n"


def _loop():
    last = 0
    while not _stop.is_set():
        if time.monotonic()-last >= 15:
            last = time.monotonic()
            try:
                _send("http://127.0.0.1:9091/metrics/job/dishari_nova",
                      prometheus_text().encode(), "text/plain; version=0.0.4", "PUT")
                _state.update(last_metrics_push=time.time(), metrics_error=None)
            except Exception as exc:
                _state["metrics_error"] = type(exc).__name__
        batch = []
        try:
            batch.append(_pending.get(timeout=0.5))
            while len(batch) < 100:
                batch.append(_pending.get_nowait())
        except queue.Empty:
            pass
        if batch:
            try:
                _otlp(batch)
                _state.update(last_otlp_push=time.time(), otlp_error=None)
            except Exception as exc:
                _state["otlp_error"] = type(exc).__name__
                _state["dropped_events"] += len(batch)


def startup():
    global _thread
    if enabled() and not (_thread and _thread.is_alive()):
        _stop.clear()
        _thread = threading.Thread(target=_loop, daemon=True, name="nova-observability")
        _thread.start()


def shutdown():
    _stop.set()
    if _thread:
        _thread.join(timeout=2)
