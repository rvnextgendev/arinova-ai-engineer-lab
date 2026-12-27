# Governed GitHub CI/CD pilot (opt-in)

The factory's existing local/legacy and draft-PR-only paths remain unchanged when
the new flags are unset. This pilot supports **new/local Python 3.11 applications
in a separate private allowlisted repository with base main**. It is not a
production deployment system. It does real GitHub Actions checks, a separately
requested protected merge, and post-merge GitHub artifact delivery.

## 1. Prepare a disposable target (operator, once)

Use a private repository such as `rvnextgendev/square-root-demo` initialized with
README.md. Do not use the factory repository. Keep the authorized target private.
Install GitHub CLI, authenticate locally (`gh auth status`), and verify the
selected owner's private repo. Do not record credentials in source or logs.
The identity must be able to create branches/draft PRs and read Actions,
check runs and branch protection; merge requires the appropriate GitHub
permissions. Use an ordinary least-privilege identity, not a bypass account.

Create a trusted independent acceptance script in
`DISHARI_ACCEPTANCE_DIR/square-root-demo.py` (the square-root test guide provides
one). Before PM intake, copy **exact** templates from
`dishari-nova-integrated/examples/cicd/feature-ci.yml` and `main-ci.yml` into
the target's `.github/workflows/` folder; copy the operator acceptance script to
`.github/nova-acceptance.py`. Commit these trusted files to target main with
README.md. Use LF/UTF-8 without BOM, no other files. Run the templates only on
GitHub-hosted runners; they isolate generated Python execution in read-only
network-disabled Docker and use read-only checkout credentials. Review workflow
dependencies before any production use (version tags and image tag are pilot
defaults, not pinned supply-chain digests). Initial main CI may fail before
source exists; this is expected, not a feature CI success.

Configure GitHub main branch protection (requires repository plan/permissions):
- Require pull requests and at least one GitHub-side approval; dismiss stale
  approvals. Enable strict required status checks (branch up to date).
- Require the actual `nova-feature-validation` check, with GitHub Actions as
  expected app (select after the first pilot CI run makes it available).
- Enforce restrictions for admins, disable force pushes and bypass allowances;
  use no bypass users/apps. Enable ordinary **merge commits**. No squash/rebase
  for the pilot; the verified merge must have the approved base and feature
  commits as parents and the reviewed source tree.
- If GitHub refuses required protection settings or the identity cannot read
  classic branch protection, automated merge stays blocked. Do not weaken
  protection. This pilot does not automate ruleset-only policies.

## 2. Start the factory

In the same PowerShell session where the independent acceptance directory,
worker and model are already configured:

```powershell
$env:DISHARI_DEMO_LOGIN = "1"
$env:DISHARI_REVIEW_MODE = "1"
$env:DISHARI_GITHUB_AUTO = "0"
$env:DISHARI_GITHUB_OWNER = "rvnextgendev"
$env:DISHARI_GOVERNED_PR = "1"
$env:DISHARI_GOVERNED_PR_REPOS = "rvnextgendev/square-root-demo"
$env:DISHARI_GOVERNED_CI = "1"
$env:DISHARI_GOVERNED_MERGE = "1" # optional; new PM intake pins this permission
.\start-monitoring.ps1 -StartFactory -Port 8795
```

With CI disabled, existing README-only draft PRs and local jobs still work.
Set merge to 0 to observe CI without the explicit merge actions. Do not
retroactively upgrade an existing draft: use fresh PM intake.

## 3. Governed lifecycle

Create a local square-root draft, repository square-root-demo, main. Assign PM
review with automatic feature branch/draft PR selected. The factory checks and
pins the exact template blob SHAs and acceptance script, base and merge policy.
PM approves, admin approves RTF and generates. Developer reviews the source and
submits actual Docker validation. The factory creates the deterministic draft
branch/PR. Trusted hidden workflow files stay on the base and cannot be edited
by generated source.

Open the review's **Live CI/CD** panel. Poll every 15 seconds or refresh; actual
GitHub workflow attempts for the exact head and branch are shown. Push or manual
dispatch runs on the exact commit count; unrelated PR runs, stale SHAs, missing
or skipped checks do not. GitHub Actions push/PR triggers run automatically; if no exact run is visible
after publication, Nova requests an exact-branch workflow dispatch using the
operator credential (Actions write permission). A delayed push event can
produce another run; only the latest exact run counts. If the dispatch is
unavailable or ambiguous, Nova records manual_required without bypassing CI.
Use GitHub Actions
→ Nova target feature CI → Run workflow, selecting the exact factory branch.
Do not select main; confirm the run's exact commit SHA. A pending or failed
run blocks every engineering-through-release approval. Fix the issue via
developer return and fresh revision, or re-run the same failing infrastructure
attempt through GitHub. Never change templates or the base during intake.

After all Nova roles approve, sign in as release. Use **Prepare approved PR for
GitHub review**, enter 10+ character rationale and confirm. This changes draft
to ready only after the strict protection and exact feature CI checks pass.
Obtain an independent GitHub PR approval. Then explicitly click **Merge approved
PR to main** with rationale. GitHub validates the protected branch, required
check, review and expected head SHA; the factory verifies actual merge parents
and tree. If base/head changed, start new approved intake rather than rebasing
or force-pushing. A failed or ambiguous write must be reconciled via fresh live
status/PR; the endpoint rechecks remote state before further operations.

## 4. Main CI and delivery

After merge the main workflow runs compile/tests and independent acceptance on
the exact merged commit. It packages tracked source excluding .github and uploads
a GitHub Actions ZIP artifact named `nova-source-<merge-sha>`. The UI reports
main run and actual artifact availability, with a link to the GitHub run.
If no push run occurs, dispatch the main workflow on main only while it is still
the exact approved merged SHA. Do not claim a newer run as evidence for this
release. Download the artifact from the workflow page. No runtime staging,
production deployment, automatic rollback, or external failure-token action is
implemented by this increment.

## 5. Test and scope

```powershell
python -m pytest -q tests/test_governed_ci.py tests/test_human_review.py tests/test_codegen_lifecycle.py tests/test_direct_reliability.py
```

Fixture tests deliberately stub GitHub and worker calls; they verify policy,
stale evidence rejection, protection gates, authorized explicit merge and
post-merge artifact correlation, without remote writes. A live target run is a
separate operator validation. Polling reads GitHub API; it does not export
pipeline metrics to Grafana or implement webhooks yet.
