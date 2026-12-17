# Dishari Nova — local verification (Windows)

**Branch:** `integration/nova-v07` · **Recommended first test:** a bounded Python calculator with an independent acceptance contract.

Use this checklist to verify the guided workspace, exact requirement approval, review handoffs, developer editor, Docker validation, role gates and optional **real** feature-branch/draft-PR publication. Run Phase A first (no GitHub writes), then Phase B into a disposable private repository. The app never merges a PR or deploys to production. These are local demo identities, not enterprise SSO or production RBAC.

## 1. Get the branch and install dependencies

Open Windows PowerShell in the existing repository worktree. If the branch is checked out in another worktree, run `git worktree list` and use that path. Do not reset or overwrite local changes.

```powershell
cd C:\Users\RajeshDas\source\arinova-ai-engineer-lab
git status --short
git checkout integration/nova-v07
git pull --ff-only origin integration/nova-v07
git log -1 --oneline
cd dishari-nova-integrated
```

Use your actual clone path if different. Save/stash any local changes safely before switching or pulling. If the branch is not present locally, fetch and use `git switch --track origin/integration/nova-v07` instead of the checkout command.

Check Python 3.11, Git, Docker Desktop (Linux containers) and installed Ollama models:

```powershell
py -3.11 --version
git --version
docker version
ollama list
```

Install or update the existing virtual environment:

```powershell
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.11 -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install -r requirements-e2e.txt
```

If local PowerShell execution policy blocks an authorized script, use `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` for this shell only, subject to your organization's policy. No .NET SDK is required for this Python-only verification. The full launcher also builds the .NET 10 Employee Management sample and requires its SDK/runtime.

## 2. Automated regression and browser checks (no live GitHub writes)

Complete active work and preferably run these checks in a disposable validation clone with no live worker running. The governed browser script boots its own temporary local app, databases and job fixtures; **Docker execution is stubbed and GitHub uses an in-memory fixture**.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m playwright install chromium

$env:DISHARI_E2E_PR = "0"
.\.venv\Scripts\python.exe e2e\governed_lifecycle_check.py

$env:DISHARI_E2E_PR = "1"
.\.venv\Scripts\python.exe e2e\governed_lifecycle_check.py

Remove-Item Env:DISHARI_E2E_PR -ErrorAction SilentlyContinue
```

Expected baseline: 148/148 pytest checks passed and two "Governed lifecycle browser smoke passed" messages. A later revision can change the count. Stop on nonzero exit and investigate. These tests validate application behavior; they do **not** certify your machine's real Docker/Ollama or GitHub permissions.

## 3. Prepare real local generation

Start Ollama and Docker Desktop. Do not start a duplicate service if port 11434 is already listening. For a Direct-only Python smoke test, a plain Python image avoids needing the separately provided OpenHands worker image.

```powershell
docker version --format '{{.ServerVersion}}'
ollama pull llama3.2:3b
ollama list
Invoke-RestMethod http://127.0.0.1:11434/api/tags

docker pull python:3.11-slim
docker run --rm python:3.11-slim python -c "import urllib.request as u; print(u.urlopen('http://host.docker.internal:11434/api/tags',timeout=10).status)"
```

Expected: an installed model named `llama3.2:3b` and HTTP 200 from the container probe. Do not proceed if Docker cannot reach Ollama. The shared image environment variable below is named for OpenHands, but the plain image is sufficient for **Direct generation and standard-library validation only**. Do not select OpenHands with it. The existing `preflight.ps1` specifically checks OpenHands SDK imports and is not the Direct-only probe.

Keep live data and completed jobs for investigation. To isolate the smoke test from existing review/job history, optionally set persistent paths **before the first launch** in that terminal:

```powershell
$demo = Join-Path $env:LOCALAPPDATA "DishariNova\verification-$(Get-Date -Format yyyyMMdd-HHmmss)"
New-Item -ItemType Directory -Force $demo | Out-Null
$env:DISHARI_CODEGEN_DIR = Join-Path $demo "jobs"
$env:DISHARI_APPROVAL_DB = Join-Path $demo "approvals.db"
$env:DISHARI_HUMAN_REVIEW_DB = Join-Path $demo "human-review.db"
$env:DISHARI_DEMO_AUTH_DB = Join-Path $demo "auth.db"
$env:DISHARI_COST_DB = Join-Path $demo "cost.db"
$env:DISHARI_EVENTS_DB = Join-Path $demo "events.db"
$env:DISHARI_ROUTING_DB = Join-Path $demo "routing.db"
Write-Host "Verification data folder: $demo"
```

If using this optional isolation, set these paths before running `start.ps1`; keep the same values when restarting for Phase B. Existing unrelated studios may have their own database settings.

In the **same PowerShell terminal** that will run the factory:

```powershell
$env:DISHARI_DEMO_LOGIN = "1"
$env:DISHARI_REVIEW_MODE = "1"
$env:DISHARI_GITHUB_AUTO = "0"
$env:DISHARI_GOVERNED_PR = "0"
$env:DISHARI_MONITORING = "0"
$env:DISHARI_OPENHANDS_IMAGE = "python:3.11-slim"
$env:DISHARI_CODEGEN_MODEL = "llama3.2:3b"
$env:OLLAMA_URL = "http://127.0.0.1:11434"
$env:DISHARI_RTF_TIMEOUT = "180"

.\start.ps1 -SkipInstall -Port 8795
```

Keep this terminal running. Open <http://127.0.0.1:8795/login>. If port 8795 is occupied, check the existing process rather than ending an active job:

```powershell
Get-NetTCPConnection -LocalPort 8795 -State Listen
```

Use `-Port 8796` and <http://127.0.0.1:8796/login> if appropriate. Use the same address/port throughout. Stop with Ctrl+C **only after finishing active jobs and review handoffs**. A restart can archive an original live job, so enroll the passing job before restarting.

## 4. Accounts and the guided workspace

The demo username/password pairs are equal (unless changed locally). Only on localhost; never expose this demo login to a network. Use a normal browser profile for admin and a **separate browser profile or InPrivate/Incognito session** for assigned reviewers, so switching roles does not overwrite the admin's cookies. Sign out and sign in as the next reviewer within that separate session. Do not rely on two normal tabs of the same profile to isolate roles.

| Username | Demo password | What to verify |
|---|---|---|
| admin | admin | Prepare RTF, assign reviews, start generation, observe results |
| manager | manager | Approve exact scope and acceptance scenarios before execution |
| developer | developer | Review/edit/compare source, save revision, submit validation |
| engineering | engineering | Approve architecture, maintainability, interfaces and evidence |
| qa | qa | Inspect automated and independently executed regression results |
| security_reviewer | security_reviewer | Inspect security findings, permissions and dependencies |
| product_owner | product_owner | Confirm agreed business acceptance scenarios |
| release | release | Confirm all evidence and release readiness, no deployment |

`devops` and `management` accounts remain available for their authorized studios; they are not required approval gates in the governed lifecycle.

Sign in as admin. On **Overview**, verify **Your workspace**, **Start a requirement**, **Manage review queue** and navigation modes. Open **My Workspace**, try menu search ("approval", "regression", "pull request"), pin a studio and change Appearance. Check **All Studios** still exposes the existing authorized menus. Use the guided links rather than copying IDs where possible.

## 5. Phase A — complete the governed workflow locally

### A1. Admin: create a real requirement draft

From Overview select **Start a requirement** (or **Requirement Approval & Execution**). Use the following example exactly: the repository name and acceptance marker activate an operator-owned calculator contract independent of generated tests.

| Field | Value |
|---|---|
| Project type | Local workspace |
| Repository name | `calculator-four-ops-demo` |
| Base branch | `main` |
| Model (Advanced) | `llama3.2:3b` |
| Engine (Advanced) | `direct` |
| Generation timeout | 600 seconds per attempt |
| Maximum engine attempts | 2 |

Paste into Business requirement:

> Create calculator.py with add, subtract, multiply and divide functions accepting integers and decimals. Support negative numbers. Division by zero must raise ValueError. Reject strings, None and booleans with TypeError for either operand. Include discoverable standard-library unittest tests in test_calculator.py covering normal and invalid inputs and a README.md. Use only the Python standard library. Acceptance contract: calculator-four-ops.

1. Select **Generate requirement draft**. Wait for the actual Ollama response. The draft ID, role, task, deliverables and open questions should be visible.
2. Review the structured fields. If necessary, edit and **Save revision**; resolve real clarifications before moving ahead (don't blindly clear them).
3. Verify the Advanced RTF JSON matches the ordinary form. Copy the draft ID as a fallback for resuming, not as a second draft.

A small model may generate invalid/incomplete output or time out on some machines; that is a genuine failure, not a passed scenario. Inspect the evidence. If necessary use a capable installed model and an appropriately approved fresh draft; do not bypass validation.

### A2. Admin: guided PM handoff

1. Click **Assign requirement review (opens new tab)** under *Project manager handoff*. Confirm the draft ID and Governed lifecycle/Requirement review type are already populated.
2. Title: `Calculator - local governed review`. Context: `Review calculator contract and acceptance scope before generation`.
3. Enter these acceptance scenarios (one per line):

```text
add(2,3) returns 5; subtract(2,5) returns -3
multiply(-3,2) returns -6; divide(5,2) returns 2.5
Decimal and negative input results are correct
divide(1,0) raises ValueError
Strings, None and booleans raise TypeError for either operand
Discoverable standard-library unit tests and README are included
```

4. Leave **Automatically create a feature branch and draft PR after developer validation** unchecked in Phase A.
5. Click **Assign to project manager**. Verify the case owner/next action points to the project manager.
6. As admin, if you approve the structured draft now, try starting it **before** the PM has approved this bound case: it must be blocked by the exact-draft gate. Do not start a different unbound draft or bypass the gate.

### A3. Manager: approve the exact requirement

1. Sign in as `manager` using the separate reviewer session.
2. Open **Open my reviews** → your calculator task (or **Open next assigned review**).
3. Verify the six scenarios and the saved requirement. The approve button is disabled until the required checklist is complete. Complete each item only after checking the proposed scope.
4. Enter a substantive rationale (for example, "Reviewed requirements and all six scenarios; division, input validation and deliverables match intended scope.") and **Record approval**.
5. Verify the recorded PM decision and its timestamp. This approves the requirement, not completed code.

### A4. Admin: start the approved execution

1. In the admin requirement tab, click **Refresh linked reviews**. Confirm the correct PM decision is recorded.
2. If necessary reload the saved draft ID using **Resume a saved requirement** → **Load saved draft**, or open the original draft link in review context.
3. Click **Approve structured draft** if still pending, then **Start approved job**. Do not edit after PM approval; changes require a new exact-draft review.
4. Monitor **Track the approved job** → Step-by-step execution progress, timeline, console, harness and **Show MCP events**. Verify the real job ID and preflight.
5. Wait for job status `passed`. Inspect original compilation/unit tests and independent acceptance evidence. A failed/timeout/clarification job is not a passing generation. If failure occurs, review the failure details, correct the cause and use a fresh approved draft when required.
6. Confirm the calculator source, test file and README are present. Search and open the job from Job History & Tracking (verify the same ID). Do not restart before enrolling the live passed job.

### A5. Admin: guided developer handoff

1. In the passed job's monitor, select **Assign developer review (opens new tab)**.
2. Verify the completed job ID and governed code review type are prefilled. Title: `Calculator - developer review`. Context: `Review generated Python source, tests and acceptance contract`.
3. Click **Assign to developer**. Existing enrolled job links should say **Open existing review**, not create another assignment. The original job must be blocked from legacy direct GitHub delivery.

### A6. Developer: test editor, immutable revisions and validation

1. Sign in as `developer` → **Open my reviews** → calculator's code review.
2. Inspect the **Next action** card, **Open source editor**, file search, calculator.py, tests and README. Use **Compare revision** to see original versus saved source.
3. Test a safe edit: add a small explanatory comment to calculator.py (no change to the business behavior). Before saving, return to the decision and try **Submit saved revision for Docker validation**; expect a message to save/discard unsaved edits. Open source again and discard or save with an actual change rationale. A saved change creates a new revision; original AI source remains unchanged.
4. Optional negative check (on this disposable case only): temporarily break an arithmetic result or add an invalid syntax line, save a revision and submit. Validation must fail and return the case to developer. Restore the correct source in a new revision and submit again. Never approve a fabricated result.
5. After saving the correct revision, enter a note such as "Reviewed calculator source and unit tests; submitted saved revision for validation." Click **Submit saved revision for Docker validation**.
6. Wait for real worker evidence. Expect compilation/unit tests, independent acceptance, credential-pattern checks and source integrity to pass. Next owner is Engineering. In Phase A there must be no GitHub publication.

### A7. Engineering, QA, security, product owner and release

For each role, sign out in the reviewer browser session, sign in with its own demo account, open assigned review, inspect evidence, check required items only when verified, fill the rationale (specific; at least 10 characters for governed approval), and record approval. A different role cannot approve the current owner's task.

| Current account | Required real evidence before approving | Expected next owner |
|---|---|---|
| engineering | Review source design, interfaces, maintainability, compilation/unit test and independent acceptance evidence | qa |
| qa | Review exact revision and execute independent normal and negative regression checks (see below) | security_reviewer |
| security_reviewer | Review credential-pattern findings, input validation, stdlib dependencies, permissions; document scope/limitations | product_owner |
| product_owner | Verify all six PM acceptance scenarios against the reviewed evidence | release |
| release | Inspect PM/developer/engineering/QA/security/product decisions, exact revision and outstanding risks | Release-ready — handoff only |

Security checks are heuristics, not a full penetration test or enterprise scanning suite. QA has to execute/record real evidence; a tick is an attestation, not an automated regression runner.

#### Independently execute QA regression in a read-only, network-disabled container

As QA, open **Source editor** (read-only for QA) → **Download revision ZIP**. Download the **current** reviewed revision (not an earlier original job). From another PowerShell terminal, run the tests in a new disposable directory:

```powershell
$zip = Read-Host "Full path to downloaded Nova review ZIP"
$zip = (Resolve-Path $zip).Path
$qaFolder = Join-Path $env:TEMP ("nova-qa-" + [guid]::NewGuid().ToString("N"))
Expand-Archive -LiteralPath $zip -DestinationPath $qaFolder
$mount = "type=bind,source=$qaFolder,target=/workspace,readonly"

docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --memory 512m --pids-limit 64 --mount $mount -e PYTHONDONTWRITEBYTECODE=1 -w /workspace python:3.11-slim python -m unittest discover -v
```

Required: discoverable tests complete successfully; check the actual count and result. Then execute this independent set of examples against the exported exact revision (same container restrictions):

```powershell
@'
from calculator import add, subtract, multiply, divide
from math import isclose
assert add(2, 3) == 5
assert subtract(2, 5) == -3
assert multiply(-3, 2) == -6
assert isclose(divide(5, 2), 2.5)
assert isclose(add(0.5, 1.5), 2.0)
assert divide(-8, 2) == -4
try:
    divide(1, 0)
except ValueError:
    pass
else:
    raise AssertionError("Expected ValueError for division by zero")
for fn in (add, subtract, multiply, divide):
    for bad in ("bad", None, True):
        for a, b in ((bad, 2), (2, bad)):
            try:
                fn(a, b)
            except TypeError:
                pass
            else:
                raise AssertionError(f"{fn.__name__}: invalid input accepted")
print("Independent QA regression passed")
'@ | docker run --rm -i --network none --cap-drop ALL --security-opt no-new-privileges --memory 512m --pids-limit 64 --mount $mount -e PYTHONDONTWRITEBYTECODE=1 -w /workspace python:3.11-slim python -
```

Expected: print "Independent QA regression passed" and exit code 0. If an assertion fails, record the actual failure and return the case for developer correction. Note the exact review ID/revision, test count and actual result in your QA rationale. Never run generated code directly on your host as part of this smoke test.

### A8. Verify final local results

- Case state: **Release-ready — handoff only**.
- Lifecycle progress: 100%, all required stage records present.
- Click milestones, inspect Role approval evidence and Audit trail; open release evidence JSON and verify exact revision digest, PM snapshot, validation and role decisions.
- No feature branch, PR, merge or deployment created for the local-only run.
- Use Job History to reopen original evidence by job ID; check search and MCP event filters.
- Optional rejection path: before final release approval, return a separately disposable revision from QA or another assigned reviewer. Verify the next owner is developer and subsequent approvals are invalidated; rerun fresh validation and approvals before release.

## 6. Phase B — verify real GitHub feature branch and draft PR

**Do not point this at the software factory repository or a production project.** Use an initialized private test repository named `calculator-four-ops-demo` under your authorized GitHub owner. Create it manually in GitHub with a README only (no other tracked files, workflows or production automation). Check the actual base branch, default `main`. This exact repository name is used by the built-in calculator contract; if you use a different repository, configure a trusted operator-owned acceptance contract or the built-in independent contract will not activate.

Open a PowerShell verification terminal. Check account connectivity and the non-production target:

```powershell
gh auth status
# Only if needed, run gh auth login and follow GitHub's approved sign-in flow.
$target = "rvnextgendev/calculator-four-ops-demo"
$baseName = "main"
gh api "repos/$target" --jq '{full_name, private, default_branch}'
$baseBefore = gh api "repos/$target/git/ref/heads/$baseName" --jq '.object.sha'
Write-Host "Base commit before run: $baseBefore"
gh api "repos/$target/pulls?state=open" --jq '.[] | {number, draft, head: .head.ref, base: .base.ref}'
```

Require private/active repository, correct owner/base, authorized content & pull-request read/write permissions and no automatic production workflow for feature branch or draft PR events. Save the original base SHA. If `gh auth status` or repository reads fail, fix access first. Never paste access tokens into requirements, screenshots or logs.

After Phase A is complete, Ctrl+C the factory terminal. In that **same factory terminal**, retain the model/worker and persistent data variables above, set:

```powershell
$env:DISHARI_GITHUB_OWNER = "rvnextgendev"
$env:DISHARI_GOVERNED_PR = "1"
$env:DISHARI_GOVERNED_PR_REPOS = "rvnextgendev/calculator-four-ops-demo"
$env:DISHARI_GITHUB_AUTO = "0"
```

Replace owner/repository with the actual permitted test target if necessary. **If the demo repository already contains implementation files, do not empty or overwrite it.** Use a different README-only private repo. For this same calculator requirement, you can reuse the factory's reviewed built-in independent contract under the alternate repository name rather than relying only on generated tests. In the factory terminal, before startup (replace the example name and allowed owner/repo):

```powershell
$repoName = "calculator-pr-pilot"
$env:DISHARI_ACCEPTANCE_DIR = Join-Path $env:LOCALAPPDATA "DishariNova\acceptance-pilot"
New-Item -ItemType Directory -Force $env:DISHARI_ACCEPTANCE_DIR | Out-Null
$contractFile = Join-Path $env:DISHARI_ACCEPTANCE_DIR "$repoName.py"
if (Test-Path $contractFile) { throw "Contract already exists; review it rather than overwrite it." }
.\.venv\Scripts\python.exe -c "import sys; from pathlib import Path; from factory.v04_harness import CALCULATOR_FOUR_OPS; Path(sys.argv[1]).write_text(CALCULATOR_FOUR_OPS, encoding='utf-8')" $contractFile
$env:DISHARI_GOVERNED_PR_REPOS = "rvnextgendev/$repoName"
```

Update the target name in the GitHub verification terminal and the requirement draft accordingly. This creates a trusted local acceptance script, not a source change to the test repository. Inspect it before running. Set it before launching and keep it available through validation. A configured owner alone does not enable live governed publication. Enter only the repository name in the draft, not owner/repo. Use the actual approved base branch, never merge or change it during the test. Start the factory with the chosen configuration:

```powershell
.\start.ps1 -SkipInstall -Port 8795
```

### B1. Fresh governed requirement and code enrollment

Repeat A1–A6 with a **new requirement draft and new job** (you cannot add PR policy to the already consumed local draft). Use the same calculator requirement; name the intake and code reviews e.g. "Calculator - GitHub PR pilot". At A2 check **Automatically create a feature branch and draft PR after developer validation**. Confirm the approved private target and pinned base SHA in the PM review. Intake only reads and pins the target; it creates no branch or PR yet. Manager verifies the target and approves. Generate, enroll the passed job, and submit the developer-approved saved revision for real Docker validation.

### B2. Check branch, commit and draft PR

After validation passes, the publication worker must create the exact saved revision in GitHub:

- **Feature branch:** `factory/<review-id>-r<revision>`
- **Commit:** based on the pinned base SHA; the review's exact files
- **PR:** open draft, targeting `main` (or the approved base name), not merged

In Human Control Center inspect the GitHub delivery cards for target, base SHA, feature branch, commit and **Open draft PR on GitHub**. Engineering/QA remain blocked if publication fails. Open the PR in GitHub and inspect Files changed and commit information. In the verification terminal:

```powershell
gh api "repos/$target/pulls?state=open" --jq '.[] | {number, draft, base: .base.ref, head: .head.ref, sha: .head.sha, url: .html_url}'
$baseAfter = gh api "repos/$target/git/ref/heads/$baseName" --jq '.object.sha'
if ($baseAfter -ne $baseBefore) { throw "Base branch changed; investigate before continuing." }
Write-Host "Base unchanged: $baseAfter"
```

Match PR head SHA to the UI, base branch, and `draft: true`. One initial passing revision should have exactly one matching open draft PR and one feature branch. A repository may contain additional earlier demo PRs; compare by reviewed case/revision, not total PR count. Do not merge.

### B3. Complete the remaining roles and failure/retry verification

Repeat A7–A8. QA must additionally verify the exact draft PR commit and its actual regression evidence (use the current exported source revision for the isolated test). Review the published code and commit at each decision. At release readiness the PR stays draft/unmerged; Nova approvals are local audit records, not GitHub-native approval reviews.

The fixture browser test in Step 2 exercises a controlled publication failure and retry without duplicate branches or PRs. For a live publication failure, read the actual error, correct CLI permissions/connectivity or configuration, and use **Retry feature branch & draft PR** on the same revision; never create a conflicting branch or PR manually. Retrying reconciles existing exact objects. If the base changed or someone edited/closed the remote PR, it must block rather than overwrite; create a fresh approved intake if appropriate. Returning a changed revision requires revalidation and a new branch/draft PR; older draft PRs remain for audit. Do not intentionally alter a shared or production remote to test this.

## 7. Acceptance checklist (mark only after actual verification)

| # | Test | Expected |
|---|---|---|
| 1 | Factory login and role home | Actual roles, authorized navigation, readable guidance |
| 2 | Menu search, pin, theme | Search works and selected/pinned views remain accessible |
| 3 | Generate & edit RTF | Plain form and JSON agree, saved draft ID and version |
| 4 | PM handoff | Exact draft ID auto-filled, project-manager queue assignment |
| 5 | Early execution | Bound unapproved PM gate blocks generation |
| 6 | Approved job | Genuine generation passes independent acceptance |
| 7 | Developer handoff | Same completed job ID auto-filled; original Git delivery blocked |
| 8 | Source editor and comparison | Search, save, discard, immutable revision, ZIP download |
| 9 | Negative validation | Failure returns to developer; no further approvals or publication |
| 10 | Local positive validation | Engineering assigned; no GitHub branch/PR |
| 11 | Role checklist & audit | Only owner can approve; evidence/checklist required |
| 12 | QA actual regression | Actual isolated tests passed with evidence recorded |
| 13 | Product acceptance & security | Criteria/risk review documented before approval |
| 14 | Release readiness | All required decisions; no production deployment |
| 15 | Job history / MCP filter | Same job ID; recorded events searchable |
| 16 | Live publishing (Phase B) | Feature branch + commit + open draft PR, exact reviewed content |
| 17 | Remote base | Unchanged SHA; no merge or deployment |
| 18 | Publication retry | Same revision reconciled; no duplicate PR/ref (automated fixture covers failure) |

Keep the commit SHA, draft/job/review IDs, revision numbers and evidence with your test notes. Do not mark a live GitHub check passed solely because the fixture passed.

## 8. Troubleshooting

| Symptom | Next check |
|---|---|
| Port already occupied | Check `Get-NetTCPConnection -LocalPort 8795 -State Listen`; use another port or stop the correct idle server |
| Role login unavailable | Confirm both DEMO_LOGIN and REVIEW_MODE are 1 in the launcher terminal; use 127.0.0.1 |
| No PM/developer handoff link | Sign in as admin; saved valid unconsumed draft with no unresolved questions, or a live passed job; refresh linked reviews |
| Manager approval blocked | Complete acceptance checklist and meaningful rationale; approve the exact saved draft; changed scope requires new intake |
| Cannot start approved job | Inspect backend/approval feedback; exact bound PM decision required; consumed draft cannot be reused |
| RTF timeout / invalid response | Check `ollama list`, `ollama ps`, Ollama host and memory; timeout can be configured; no fabricated approvals |
| Worker preflight failed | Check Docker running, image present, exact installed model, container-to-Ollama probe |
| Generation timeout / incomplete source | Inspect execution timeline and live console, use Direct for this smoke, tune timeout/model or reduce task scope |
| No independent acceptance result | Exact repo `calculator-four-ops-demo` and marker `Acceptance contract: calculator-four-ops`; or configure trusted operator contract |
| Cannot submit developer revision | Save/discard unsaved edits, add rationale; check current assigned owner |
| Review is read-only | Only current assigned role can decide; use separate sign-in sessions |
| GitHub target refused | Enable governed PR before launch, exact allowlist owner/name, private README-only repo, actual existing base and permission |
| PR creation failed | Inspect publication error; fix connectivity/scope, retry same revision; if base advanced create fresh intake |
| Old job archived after restart | Retained history is read-only; follow supported review recovery/revalidation or generate a new job instead of bypassing gates |
| Existing employee sample unavailable | Python-only SkipInstall doesn't start it; use full launcher in an idle session with .NET 10 installed |

For diagnostics collect the specific job ID, current stage, execution event/failure excerpt and non-secret configuration. Do not delete job history/databases or force-push branches during troubleshooting.

## 9. Optional broader existing product checks

The governed smoke does not exercise every unrelated studio. Use [USER-GUIDE.md](../USER-GUIDE.md) for AI Assistant/RAG, model routing, Skill Studio, Failure Studio, observability, existing-project engines, enterprise integrations and the clearly labelled DevOps simulation. To check the legacy .NET sample, install .NET 10 SDK/runtime, stop the Python-only launcher, run `start.ps1` without SkipInstall, and open <http://localhost:5080>. For full validation see `validate.ps1` and existing CI workflows. Monitoring requires its own Docker services and configured local secrets. Optional integrations are not certified by the governed workflow smoke.
