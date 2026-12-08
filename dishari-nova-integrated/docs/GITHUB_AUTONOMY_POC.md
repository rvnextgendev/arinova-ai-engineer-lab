# GitHub autonomy POC

Local, single-process, Python-only. Use synthetic repositories and trusted collaborators. The existing codegen pipeline has network-enabled generation and is not a production security boundary. Do not expose this unauthenticated local app publicly.

## Configure in PowerShell

Authenticate gh CLI with access to the issue and target repositories. Set:
```powershell
$env:DISHARI_GITHUB_OWNER = "YOUR_OWNER"
$env:DISHARI_ISSUE_REPO = "engineering-inbox"
$env:DISHARI_ISSUE_TARGETS = '{"existing":{"mode":"existing","repository":"python-demo","base_branch":"main","stack":"python"},"new":{"mode":"new","repository":"new-python-demo","stack":"python"}}'
$env:DISHARI_GITHUB_AUTO = "1"
```
Start the existing app using start.ps1 (single worker, no reload). Create labels dishari-ready and dishari-target:existing or dishari-target:new in the issue repository. Only trusted maintainers should apply these labels. Create an issue with a title and body containing acceptance criteria; apply both labels. The worker polls every 60 seconds and submits one job at a time. Existing mode clones the configured repository; new mode generates in an empty workspace. RTF may request clarification. Open GitHub Autonomy in the existing UI and refresh. Review GET /api/codegen/jobs/{id}; after passing tests, use POST /api/codegen/jobs/{id}/deliver with {"approve":true} only after review.

The SQLite ledger prevents repeated pickup of the same issue. Blocked or interrupted records require operator investigation; no automatic replay. Job state is in-memory in the existing engine, so restarting requires recovery. Disable polling by removing DISHARI_GITHUB_AUTO and restarting. No automatic PR creation, issue writeback, comments ingestion, non-Python builds, or customer isolation yet. A new target name must not already exist at delivery. Existing engine only copies supported file types and does not propagate deletions. Live integration testing required.
