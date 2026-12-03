from prometheus_client import Counter, Histogram, CollectorRegistry, generate_latest
registry=CollectorRegistry()
stages=Counter("studio_stage_executions","Stage execution outcomes",["stage","status"],registry=registry)
duration=Histogram("studio_stage_duration_seconds","Stage execution duration",["stage"],registry=registry)
def record(stage,status,seconds):
    stages.labels(stage,status).inc()
    duration.labels(stage).observe(seconds)
def render():
    return generate_latest(registry)
