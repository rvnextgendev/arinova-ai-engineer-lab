"""Disposable Docker monitoring integration smoke; never run against user data."""
import json
import os
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from factory import cost_intelligence as costs
from factory import observability_export as export
from factory.telemetry import emit


def get(url):
    with urllib.request.urlopen(url,timeout=4) as response:
        return response.read()


def wait(description,fn,timeout=120):
    end=time.monotonic()+timeout
    last=None
    while time.monotonic()<end:
        try:
            if fn():
                print(description,"OK",flush=True)
                return
        except Exception as exc:
            last=type(exc).__name__
        time.sleep(3)
    raise RuntimeError(f"{description} did not become ready; last error: {last}")


def query(url,expression):
    return json.loads(get(url+"?"+urllib.parse.urlencode({"query":expression})))


def main():
    # Explicit gate prevents test fixtures from polluting a running demonstration.
    if os.getenv("DISHARI_MONITORING_SMOKE_DISPOSABLE")!="1":
        raise SystemExit("Run only against the isolated CI monitoring stack")
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(DISHARI_COST_DB=str(Path(temp)/"usage.db"),
                          DISHARI_EVENTS_DB=str(Path(temp)/"events.db"),
                          DISHARI_MONITORING="1")
        for name,url in {
            "Grafana":"http://127.0.0.1:3001/api/health",
            "Prometheus":"http://127.0.0.1:9090/-/ready",
            "Pushgateway":"http://127.0.0.1:9091/-/ready",
            "Loki":"http://127.0.0.1:3100/ready",
            "Tempo":"http://127.0.0.1:3200/ready",
            "Alloy":"http://127.0.0.1:12345/-/ready"}.items():
            wait(name+" readiness",lambda url=url: get(url) is not None)
        job=uuid.uuid4().hex
        # Synthetic fixture explicitly marked as a test, only in ephemeral CI.
        costs.set_price("ci-fixture","ci-model",1,2)
        costs.record("ci-fixture","ci-model","ci_smoke",12,4,10,job_id=job)
        emit("codegen","ci-smoke","passed",15,job)
        export._send("http://127.0.0.1:9091/metrics/job/dishari_nova",
                     export.prometheus_text().encode(),"text/plain; version=0.0.4","PUT")
        items=[]
        while not export._pending.empty():
            items.append(export._pending.get_nowait())
        export._otlp(items)
        wait("Prometheus received measured fixture",lambda: any(
            float(r["value"][1])==12 for r in query("http://127.0.0.1:9090/api/v1/query",
                 "nova_usage_input_tokens")["data"]["result"]))
        wait("Loki received metadata logs",lambda: bool(json.loads(get(
            "http://127.0.0.1:3100/loki/api/v1/query_range?"+urllib.parse.urlencode(
                {"query":'{service_name="dishari-nova"} | nova_trace_id="'+job+'"',
                 "start":str(time.time_ns()-300_000_000_000),"end":str(time.time_ns())})))["data"]["result"]))
        # Trace-by-ID returns 404 until the actual trace is available.
        wait("Tempo received job trace",lambda: len(get(
            "http://127.0.0.1:3200/api/traces/"+job))>20)


if __name__=="__main__":
    main()
