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
    "events":[],"files":{},"harness":{"validation":"passed","acceptance":{"status":"not_configured"}}
}),encoding="utf-8")
with requirement_review.db() as c:
    c.execute("INSERT INTO drafts VALUES (?, '{}', '{}', 1, 'pending')",("ci-mission-fixture",))
print("Seeded a disposable archived job and pending draft for navigation checks.")
