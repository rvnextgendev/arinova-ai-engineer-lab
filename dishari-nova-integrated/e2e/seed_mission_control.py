"""Create explicit synthetic browser-test data in a disposable CI instance only."""
import json
import os
import time
from pathlib import Path
from factory import requirement_review

if os.getenv("DISHARI_E2E_DISPOSABLE")!="1":
    raise SystemExit("Only run in a disposable test instance")
root=Path(os.environ["DISHARI_CODEGEN_DIR"])
if root.exists():
    raise SystemExit("Refusing to modify an existing job store")
history=root/"history"
history.mkdir(parents=True)
ident="a"*32
now=time.time()
# This archived job is a test fixture, not an executed model or deployed project.
(history/(ident+".json")).write_text(json.dumps({
    "id":ident,"repository":"CI navigation fixture","status":"passed","stage":"passed",
    "started_at":now-100,"finished_at":now-90,"mode":"local","model":"fixture","engine":"direct",
    "events":[
        {"time":now-100,"message":"Harness started"},
        {"time":now-99,"message":"Harness preflight passed"},
        {"time":now-98,"message":"Execution engine selected","engine":"direct","attempt":1},
        {"time":now-97,"message":"Direct generation: unsafe_output_path","status":"unsafe_output_path","engine_attempt":1},
        {"time":now-96,"message":"Generation engine failed","error":"Worker rejected unsafe output path","engine":"direct"},
        {"time":now-95,"message":"Model switched","model_routing":True,"from_model":"fixture-small","to_model":"fixture-large"},
        {"time":now-94,"message":"Starting generation engine","engine":"direct","model":"fixture-large"},
        {"time":now-93,"message":"MCP: SKIPPED","mcp":True,"status":"skipped","reason":"Test fixture"},
        {"time":now-92,"message":"Direct generation: validated_output","status":"validated_output","engine_attempt":2},
        {"time":now-91,"message":"Compilation and generated unit tests passed"}
    ],"files":{},"harness":{"validation":"passed","acceptance":{"status":"not_configured"}}
}),encoding="utf-8")
with requirement_review.db() as c:
    c.execute("INSERT INTO drafts VALUES (?, '{}', '{}', 1, 'pending')",("ci-mission-fixture",))
print("Seeded a disposable archived job and pending draft for navigation checks.")
