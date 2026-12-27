# Requirement prompt frameworks (RTF and CO-STAR)

RTF remains the default; no user action, DB migration, new paid service or
runtime dependency is required. Existing approved RTF configurations remain
compatible. CO-STAR is an optional local Ollama normalization workflow.

## Addition pilot (interactive steps)

1. Start the factory with the existing local review/monitoring launcher. Use
   the addition pilot's operator-owned acceptance contract and, if testing
   real CI/CD, the separate private target and settings in
   [GOVERNED_CI_CD_RUNBOOK.md](GOVERNED_CI_CD_RUNBOOK.md).
2. Sign in as local admin and open Requirement Approval & Execution.
3. Enter the business requirement (for example, add two finite numbers using
   Python 3.11, reject invalid input, add discoverable unit tests and README).
   Keep the original scope authoritative; do not enter credentials.
4. Select **CO-STAR** under Prompt framework. Keep Project type Local workspace,
   the pilot repository, main, and your existing local model/engine settings.
   Click Generate requirement draft.
5. Review Context, Objective/scope, Style, Tone, Audience and
   Response/deliverables. The engineering role and clarification fields remain
   available. Correct any invented or missing constraints. Resolve all
   questions and save the revision. The JSON fields for Objective and Response
   intentionally remain `task` and `format` for existing downstream consumers.
6. Assign the exact saved draft to PM. The Human Control Center displays all
   CO-STAR fields, original scope, and the acceptance scenarios. Obtain PM
   approval, return to admin, refresh linked reviews, approve and start.
7. Verify the execution timeline shows **CO-STAR schema validated** and the
   approved structured content in the job JSON. Approved jobs reuse their saved
   spec instead of regenerating it. The existing codegen, developer validation,
   tests, MCP, human role gates, CI/CD and telemetry flows are unchanged.
8. To exercise the negative gate, use a separate test draft, edit a CO-STAR
   field after PM review, save and confirm the old PM decision cannot authorize
   generation. Obtain a new exact PM review. Do not use a real delivery case
   for this negative test.
9. Generate a new RTF draft to verify the original form still works. Loading a
   saved RTF draft selects RTF and hides CO-STAR fields. A saved framework is
   fixed; choose a different framework only for a new draft.

## API and verification

POST /api/requirement-review/draft with the existing request fields and
optional `"framework": "costar"` (omit or use `"rtf"` for legacy behavior).
The server validates the framework-specific schema and stores CO-STAR fields
with the exact configuration. A revision must conform to the saved framework;
unresolved clarifications and stale versions block approval/consumption.
Existing PM digests include the entire specification and configuration.
The existing `approved_rtf`/ `rtf` job keys are retained for compatibility;
CO-STAR jobs also carry `framework: "costar"`. Cost telemetry uses
`requirement_costar` and the same local provider ledger.

```powershell
python -m pytest -q
python e2e/governed_lifecycle_check.py
```

Fixture tests cover strict schema validation, retry, local Ollama request shape
and cost recording, legacy config, persistence, revision, exact PM binding,
and approved-job handoff. Fixtures do not execute live Ollama, Docker or
GitHub. Test real inference and CI/CD separately on the approved private pilot.
CO-STAR structures a prompt; it is not an authorization or security boundary.


## Troubleshooting local-model timeouts

The same Ollama request timeout applies to RTF and CO-STAR. Default: 180 seconds
per blocking I/O operation; configurable from 10 to 600 seconds through
Execution Settings & Recovery or the server environment before startup:

```powershell
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/tags
$env:DISHARI_RTF_TIMEOUT = "300"
# Restart only the idle factory, using the existing launcher.
```

HTTP 504 means Ollama timed out. HTTP 503 means a provider or invalid structured
response failure. No new draft is persisted in either case; the original input
remains available for an explicit retry. There is no automatic replay on a
timeout, because a slow local model may still be busy. The pre-existing single
schema-correction retry remains for malformed JSON. Check the installed model,
free memory, load and model diagnostics before retrying. Raising the timeout
does not guarantee completion on a slow or unavailable local model.
