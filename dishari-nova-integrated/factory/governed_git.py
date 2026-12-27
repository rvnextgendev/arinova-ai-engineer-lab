"""Opt-in GitHub publication of an already validated, immutable review revision.

Use Git data APIs, not a checkout of untrusted code. Never write the base ref,
force-push, run project scripts, mark a PR ready, merge, or deploy.
"""
import hashlib
import json
import os
import re
import subprocess
from pathlib import PurePosixPath
from urllib.parse import quote, urlencode

SHA = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
OWNER = re.compile(r"[A-Za-z0-9-]{1,100}")
BASE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,100}")


class PublicationError(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise PublicationError(message)


def api(method, path, data=None):
    args = ["gh", "api", "--hostname", "github.com", "--method", method, path]
    if data is not None:
        args += ["--input", "-"]
    try:
        result = subprocess.run(args, input=json.dumps(data) if data is not None else None,
                                text=True, capture_output=True, timeout=60,
                                env={**os.environ, "GH_PROMPT_DISABLED": "1"})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PublicationError("GitHub CLI unavailable or timed out; check gh authentication and connectivity") from exc
    if result.returncode:
        # Do not persist CLI output: error bodies can contain sensitive details.
        status = re.search(r"HTTP ([0-9]{3})", result.stderr or "")
        raise PublicationError("GitHub API request failed" + (" (HTTP "+status[1]+")" if status else "")
                               + "; inspect permissions or connectivity, then retry")
    # GitHub dispatch may return HTTP 204 and no body; all other calls still
    # require JSON so an empty merge/publication response cannot be trusted.
    if method=="POST" and path.endswith("/dispatches") and not result.stdout.strip():
        return {}
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise PublicationError("Invalid GitHub response") from exc


def configured(config):
    require(os.getenv("DISHARI_GOVERNED_PR") == "1", "Enable DISHARI_GOVERNED_PR=1 before requesting live GitHub publication")
    owner = os.getenv("DISHARI_GITHUB_OWNER", "")
    repo, base = config.get("repository", ""), config.get("base_branch", "main")
    require(OWNER.fullmatch(owner) and NAME.fullmatch(repo)
            and repo.lower() != "arinova-ai-engineer-lab", "Use an internal target repository, not the factory itself")
    require(BASE.fullmatch(base) and all(p and not p.startswith(".") and not p.endswith(".") and not p.endswith(".lock")
                                       for p in base.split("/")) and ".." not in base
            and not base.startswith("factory/"), "Invalid or reserved base branch")
    full = owner + "/" + repo
    allowed = {x.strip().lower() for x in os.getenv("DISHARI_GOVERNED_PR_REPOS", "").split(",") if x.strip()}
    require(full.lower() in allowed, "Target repository is not in DISHARI_GOVERNED_PR_REPOS")
    require(config.get("mode") in {"local","new","existing"}, "Unsupported publication mode")
    return full, base


def repository(full):
    root = "repos/" + full
    info = api("GET", root)
    require(info.get("full_name", "").lower() == full.lower() and info.get("private") is True
            and not info.get("archived") and not info.get("disabled"), "Target must be an active private repository")
    require(info.get("permissions", {}).get("push", True), "GitHub identity lacks write permission")
    return root


def ref_sha(root, branch):
    ref = api("GET", root + "/git/ref/heads/" + quote(branch, safe="/"))
    sha = ref.get("object", {}).get("sha", "")
    require(ref.get("ref") == "refs/heads/" + branch and SHA.fullmatch(sha), "Invalid or missing base branch")
    return sha


def git_tree(root, commit):
    result = api("GET", root + "/git/commits/" + commit)
    tree = result.get("tree", {}).get("sha", "")
    require(SHA.fullmatch(tree), "GitHub returned an invalid base tree")
    return tree


def flat_tree(root, tree):
    result = api("GET", root + "/git/trees/" + tree + "?recursive=1")
    require(result.get("truncated") is False and isinstance(result.get("tree"), list), "Target tree incomplete or too large")
    values = {}
    for item in result["tree"]:
        if item.get("type") == "tree":
            continue
        path, mode, sha = item.get("path", ""), item.get("mode"), item.get("sha", "")
        require(path and path not in values and item.get("type") == "blob" and mode in {"100644", "100755"}
                and SHA.fullmatch(sha), "Symlinks, submodules or unsupported target entries are not permitted")
        values[path] = (mode, sha)
    return values


def capture_target(config):
    """Read and pin the exact private target and base commit before PM approval."""
    full, base = configured(config)
    root = repository(full)
    sha = ref_sha(root, base)
    tree = git_tree(root, sha)
    entries = flat_tree(root, tree)
    target = {"repository": full, "base_branch": base, "base_sha": sha, "base_tree": tree, "mode": config["mode"]}
    if os.getenv("DISHARI_GOVERNED_CI") == "1":
        from .governed_ci import capture
        target["ci"] = capture(config, entries)
    elif config["mode"] != "existing":
        require(set(entries) <= {"README.md"}, "New/local scaffold PR requires a pre-initialized README-only repository; use Existing mode otherwise")
    return target


def guard_target(target):
    full = target["repository"]
    cfg = {"repository": full.split("/", 1)[1], "base_branch": target["base_branch"], "mode": target["mode"]}
    current, base = configured(cfg)
    require(current.lower() == full.lower() and base == target["base_branch"], "Approved GitHub target configuration changed")
    root = repository(full)
    require(ref_sha(root, base) == target["base_sha"], "Base branch advanced; create a fresh approved intake and rerun validation")
    return root


def branch_name(case_id, revision):
    require(re.fullmatch(r"[a-f0-9]{32}", case_id) and isinstance(revision, int) and revision >= 0,
            "Invalid review identity")
    return "factory/" + case_id + "-r" + str(revision)


def blob_sha(text):
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def tree_plan(root, target, files):
    baseline = flat_tree(root, target["base_tree"])
    if target.get("ci"):
        from .governed_ci import check_baseline
        check_baseline(target, baseline)
    elif target["mode"] != "existing":
        require(set(baseline) <= {"README.md"}, "Scaffold target no longer has a README-only base")
    else:
        visible = {p for p in baseline if not any(part.startswith(".") or part=="__pycache__" for part in p.split("/"))}
        require(visible <= set(files), "Existing tracked source deletion is not supported")
        tests = {p for p in visible if PurePosixPath(p).name.startswith("test") and p.endswith(".py")}
        require(all(blob_sha(files[p]) == baseline[p][1] for p in tests),
                "Existing baseline tests must not be changed or removed")
    expected = dict(baseline)
    changes = []
    folded = {p.casefold(): p for p in baseline}
    for path, content in sorted(files.items()):
        require(not target.get("ci") or path not in target["ci"]["files"], "Trusted CI files are not editable by generated revisions")
        require(len(path)<=200 and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}",part)
                    and not part.endswith(".") and part not in {"__pycache__","node_modules","venv"}
                    for part in path.split("/")) and PurePosixPath(path).suffix.lower() in
                    {".py",".md",".txt",".json",".toml",".yaml",".yml",".cfg",".ini"},
                "Unsafe or unsupported reviewed Git path")
        require(path.casefold() not in folded or folded[path.casefold()] == path, "Case-colliding target path")
        require(not any(p.startswith(path+"/") or path.startswith(p+"/") for p in baseline), "Target file/directory collision")
        mode = baseline.get(path, ("100644", ""))[0]
        sha = blob_sha(content)
        if baseline.get(path) == (mode, sha):
            continue
        expected[path] = (mode, sha)
        changes.append({"path": path, "mode": mode, "type": "blob", "content": content})
    require(changes, "No changes compared with the approved base; no PR can be created")
    return changes, expected


def existing_ref(root, branch):
    entries = api("GET", root+"/git/matching-refs/heads/"+quote(branch, safe="/"))
    matching = [r for r in entries if r.get("ref") == "refs/heads/"+branch]
    require(len(matching) <= 1, "Ambiguous feature branch")
    if not matching:
        return None
    sha = matching[0].get("object", {}).get("sha", "")
    require(SHA.fullmatch(sha), "Invalid feature branch commit")
    return sha


def verify_commit(root, sha, target, expected):
    require(SHA.fullmatch(sha), "Invalid feature commit")
    commit = api("GET", root + "/git/commits/" + sha)
    require([p.get("sha") for p in commit.get("parents", [])] == [target["base_sha"]],
            "Feature branch already exists with an unexpected parent; refusing to overwrite")
    tree = commit.get("tree", {}).get("sha", "")
    require(SHA.fullmatch(tree) and flat_tree(root, tree) == expected,
            "Feature branch already exists with different content; refusing to overwrite")
    return tree


def find_pr(root, target, branch):
    query = urlencode({"state":"all","head":target["repository"].split("/")[0]+":"+branch,
                       "base":target["base_branch"],"per_page":100})
    prs = api("GET", root + "/pulls?" + query)
    require(isinstance(prs, list) and len(prs) <= 1, "Ambiguous PR history for this exact feature branch")
    return prs[0] if prs else None


def validate_pr(pr, target, branch, sha):
    head, base = pr.get("head", {}), pr.get("base", {})
    require(pr.get("state") == "open" and pr.get("draft") is True and not pr.get("merged")
            and head.get("ref") == branch and head.get("sha") == sha
            and base.get("ref") == target["base_branch"] and base.get("sha") == target["base_sha"]
            and (head.get("repo") or {}).get("full_name", "").lower() == target["repository"].lower()
            and (base.get("repo") or {}).get("full_name", "").lower() == target["repository"].lower(),
            "PR is not an open draft for the exact approved head and base commits; review is blocked")
    number = pr.get("number")
    require(isinstance(number, int) and not isinstance(number,bool) and number > 0, "Invalid PR number")
    return number


def publish(target, case_id, revision, digest, files):
    """Publish deterministic per-revision ref and draft PR; retries reconcile remote state."""
    root = guard_target(target)
    branch = branch_name(case_id, revision)
    changes, expected = tree_plan(root, target, files)
    sha = existing_ref(root, branch)
    if not sha:
        tree = api("POST", root+"/git/trees", {"base_tree":target["base_tree"],"tree":changes}).get("sha", "")
        require(SHA.fullmatch(tree) and flat_tree(root,tree)==expected, "Created tree did not match reviewed files")
        sha = api("POST", root+"/git/commits", {"message":f"Dishari Nova review {case_id} revision {revision}",
                  "tree":tree,"parents":[target["base_sha"]]}).get("sha", "")
        require(SHA.fullmatch(sha), "Invalid created commit")
        # Recheck base just before writing the feature ref. Never update an existing ref.
        guard_target(target)
        try:
            api("POST",root+"/git/refs",{"ref":"refs/heads/"+branch,"sha":sha})
        except PublicationError:
            reconciled=existing_ref(root,branch)
            if not reconciled: raise
            sha=reconciled
    tree = verify_commit(root,sha,target,expected)
    require(existing_ref(root,branch)==sha, "Feature branch changed before PR creation")
    guard_target(target)
    pr = find_pr(root,target,branch)
    if pr is None:
        try:
            pr=api("POST",root+"/pulls",{"title":f"Dishari Nova review {case_id[:12]} (r{revision})",
                   "body":f"Governed review {case_id}, revision {revision}.\nReviewed source digest: {digest}.\n"
                          "Draft only: engineering, QA, security, product-owner and release gates remain required. No auto-merge.",
                   "head":branch,"base":target["base_branch"],"draft":True})
        except PublicationError:
            pr=find_pr(root,target,branch)
            if pr is None: raise
    number=validate_pr(pr,target,branch,sha)
    # Fetch the actual PR and ref rather than trusting the create response.
    result={"branch":branch,"commit":sha,"tree":tree,"number":number,
            "url":f"https://github.com/{target['repository']}/pull/{number}","draft":True}
    verify_publication(target,result)
    return result


def verify_publication(target, publication):
    root=guard_target(target)
    require(existing_ref(root,publication["branch"])==publication["commit"],"Published feature branch changed")
    pr=api("GET",root+"/pulls/"+str(publication["number"]))
    require(validate_pr(pr,target,publication["branch"],publication["commit"])==publication["number"],
            "PR identity changed")

