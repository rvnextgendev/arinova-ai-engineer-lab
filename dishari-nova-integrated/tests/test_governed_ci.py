"""Private target CI/merge fixture; no live GitHub or deployment writes."""
import copy
import time
import json
import pytest
from factory import governed_ci as ci, governed_git as git, codegen, human_review, requirement_review
from governed_git_fixture import FakeGitHub
from test_human_review import client, login, post, view, API, IDENT


class CIHub(FakeGitHub):
    def __init__(self,files):
        super().__init__(files)
        self.feature_state="pending"
        self.main_state="pending"
        self.strict=True
        self.approved=False
        self.merge_calls=0
        self.run_attempt=1
        self.older_success=False

    def api(self,method,path,data=None):
        if path=="graphql":
            assert method=="POST" and data["variables"]=={"id":"PR_fixture"}
            self.prs[0]["draft"]=False
            self.calls.append((method,path,data))
            return {"data":{"markPullRequestReadyForReview":{"pullRequest":{"isDraft":False}}}}
        relative=path.removeprefix(self.root)
        if method=="POST" and relative=="/actions/workflows/feature-ci.yml/dispatches":
            assert data["ref"]==self.prs[0]["head"]["ref"]
            self.calls.append((method,relative,data))
            return {}
        if method=="GET" and relative.startswith("/actions/workflows/"):
            from urllib.parse import parse_qs
            args=parse_qs(relative.split("?",1)[1])
            if args["event"]==["workflow_dispatch"]:return {"workflow_runs":[]}
            assert args["event"]==["push"]
            is_main="main-ci.yml" in relative
            state=self.main_state if is_main else self.feature_state
            if state=="pending":return {"workflow_runs":[]}
            run={"event":"push","head_sha":args["head_sha"][0],"head_branch":args["branch"][0],
                 "path":ci.MAIN if is_main else ci.FEATURE,"id":2 if is_main else 1,
                 "run_number":2,"run_attempt":self.run_attempt,"status":"in_progress" if state=="running" else "completed",
                 "conclusion":"success" if state=="passed" else "failure"}
            runs=[run,{**run,"head_sha":"f"*40,"run_number":99,"conclusion":"success"}]
            if self.older_success:runs.append({**run,"id":3,"run_number":1,"conclusion":"success","status":"completed"})
            return {"workflow_runs":runs}
        if method=="GET" and "/attempts/" in relative:
            main=relative.startswith("/actions/runs/2/")
            return {"jobs":[{"name":ci.MAIN_JOB if main else ci.FEATURE_JOB,"status":"completed","conclusion":"success",
                             "check_run_url":"https://api.github.com/"+self.root+"/check-runs/"+("2" if main else "1")}]}
        if method=="GET" and relative.startswith("/check-runs/"):
            main=relative.endswith("/2")
            return {"name":ci.MAIN_JOB if main else ci.FEATURE_JOB,"head_sha":self.refs["main"] if main else self.refs[self.prs[0]["head"]["ref"]],
                    "conclusion":"success","app":{"id":42}}
        if method=="GET" and relative=="/branches/main/protection":
            return {"required_status_checks":{"strict":self.strict,"checks":[{"context":ci.FEATURE_JOB,"app_id":42}]},
                    "required_pull_request_reviews":{"required_approving_review_count":1,"dismiss_stale_reviews":True},
                    "enforce_admins":{"enabled":True},"allow_force_pushes":{"enabled":False}}
        if method=="PUT" and relative=="/pulls/1/merge":
            self.merge_calls+=1
            assert not self.prs[0]["draft"] and data["merge_method"]=="merge"
            head=self.refs[self.prs[0]["head"]["ref"]]
            assert data["sha"]==head
            if not self.approved:raise git.PublicationError("GitHub review required")
            sha="e"*40
            self.commits[sha]={"sha":sha,"tree":copy.deepcopy(self.commits[head]["tree"]),"parents":[{"sha":self.base},{"sha":head}]}
            self.refs["main"]=sha
            self.prs[0].update(merged=True,state="closed",merge_commit_sha=sha)
            return {"merged":True,"sha":sha}
        if method=="GET" and relative.startswith("/actions/runs/2/artifacts"):
            return {"artifacts":[{"id":8,"name":"nova-source-"+self.refs["main"],"expired":False}]}
        return super().api(method,path,data)

    def pr_view(self,pr):
        return {**super().pr_view(pr),"node_id":"PR_fixture"}


@pytest.fixture
def hub(tmp_path,monkeypatch):
    contract="print('Trusted contract')\n"
    (tmp_path/"calculator-four-ops-demo.py").write_text(contract)
    monkeypatch.setenv("DISHARI_ACCEPTANCE_DIR",str(tmp_path))
    monkeypatch.setenv("DISHARI_GOVERNED_PR","1")
    monkeypatch.setenv("DISHARI_GOVERNED_CI","1")
    monkeypatch.setenv("DISHARI_GOVERNED_MERGE","1")
    monkeypatch.setenv("DISHARI_GITHUB_OWNER","example")
    monkeypatch.setenv("DISHARI_GOVERNED_PR_REPOS","example/calculator-four-ops-demo")
    files={"README.md":"# Seed\n",ci.FEATURE:(ci.TEMPLATES/"feature-ci.yml").read_text(),
           ci.MAIN:(ci.TEMPLATES/"main-ci.yml").read_text(),ci.CONTRACT:contract}
    h=CIHub(files);monkeypatch.setattr(git,"api",h.api)
    return h


def config():
    return {"repository":"calculator-four-ops-demo","base_branch":"main","mode":"local","requirements":"Create calculator"}


def test_trusted_templates_and_no_generated_workflow(hub,monkeypatch):
    target=git.capture_target(config())
    assert target["ci"]["merge"] and set(target["ci"]["files"])=={ci.FEATURE,ci.MAIN,ci.CONTRACT}
    assert not hub.write_calls()
    with pytest.raises(git.PublicationError):
        git.tree_plan(hub.root,target,{"calc.py":"x=1",ci.FEATURE:"untrusted"})
    _,expected=git.tree_plan(hub.root,target,{"calc.py":"x=1"})
    assert expected[ci.FEATURE][1]==target["ci"]["files"][ci.FEATURE]
    hub.trees[target["base_tree"]][ci.CONTRACT]=("100644","f"*40)
    with pytest.raises(git.PublicationError,match="matching operator"):
        git.capture_target(config())
    monkeypatch.setenv("DISHARI_GOVERNED_CI","0")
    with pytest.raises(git.PublicationError,match="README-only"):
        git.capture_target(config())


def test_latest_exact_run_and_guarded_merge(hub,monkeypatch):
    t=git.capture_target(config())
    p=git.publish(t,"d"*32,0,"digest",{"calc.py":"x=1"})
    assert ci.status(t,p)["feature"]["status"]=="pending"
    hub.feature_state="running"; assert ci.status(t,p)["feature"]["status"]=="running"
    hub.older_success=True;hub.feature_state="failed"
    with pytest.raises(git.PublicationError,match="failed"):ci.require_feature(t,p)
    with pytest.raises(git.PublicationError):ci.release(t,p,"prepare")
    hub.feature_state="passed";assert ci.require_feature(t,p)["status"]=="passed"
    hub.strict=False
    with pytest.raises(git.PublicationError,match="strict"):ci.release(t,p,"prepare")
    assert hub.prs[0]["draft"] and hub.merge_calls==0
    hub.strict=True
    monkeypatch.setenv("DISHARI_GOVERNED_MERGE","0")
    with pytest.raises(git.PublicationError,match="not enabled"):ci.release(t,p,"prepare")
    monkeypatch.setenv("DISHARI_GOVERNED_MERGE","1")
    assert ci.release(t,p,"prepare")=={"state":"ready"}
    with pytest.raises(git.PublicationError,match="review required"):ci.release(t,p,"merge")
    assert hub.refs["main"]==hub.base
    hub.approved=True
    assert ci.release(t,p,"merge")=={"state":"merged","commit":"e"*40}
    assert ci.release(t,p,"merge")=={"state":"merged","commit":"e"*40}
    assert hub.merge_calls==2 # one declined, one accepted; retry reconciles
    with pytest.raises(git.PublicationError,match="outside"):ci.status(t,p,False)
    assert ci.status(t,p,True)["main"]["status"]=="pending"
    hub.main_state="passed"
    result=ci.status(t,p,True)
    assert result["main"]["status"]=="passed" and result["artifact"]["status"]=="available"
    hub.commits["e"*40]["tree"]["sha"]="0"*40
    with pytest.raises(git.PublicationError,match="Merged commit"):ci.status(t,p,True)


def test_ci_role_gating_and_approval_evidence(client,hub,monkeypatch):
    c=client
    # The shared client fixture sets synthetic source, a fresh draft is consumed below.
    login(c,"admin")
    draftid="f"*32
    req=codegen.Requirement(requirements="Create calculator",mode="local",repository="calculator-four-ops-demo",
                            normalize_rtf=True,model="fixture",approval_id=draftid)
    spec={"role":"Developer","task":"Create calculator","format":["Python"],"clarifications":[]}
    with requirement_review.db() as db:
        db.execute("INSERT INTO drafts VALUES (?,?,?,?,?)",(draftid,requirement_review.canonical(req),json.dumps(spec),1,"approved"))
    task=post(c,"/task",{"kind":"requirement","title":"CI intake","evidence":"Approve exact private target",
                        "evidence_ref":draftid,"bind_draft":True,"workflow":"governed",
                        "criteria":["Calculator works"],"publish_pr":True},201)
    login(c,"manager");d=view(c,task["id"])
    post(c,"/"+task["id"]+"/decision",{"version":d["version"],"action":"approve","comment":"Approve exact scope and CI policy","checks":d["checklist"]})
    requirement_review.consume(req,include_routing=True,include_lifecycle=True)
    codegen.JOBS[IDENT].update(approval_id=draftid,approved_rtf=spec,governed_lifecycle=True)
    login(c,"admin")
    rid=post(c,"/code",{"job_id":IDENT,"title":"CI review","comment":"Enroll exact generated source","workflow":"governed"},201)["id"]
    login(c,"developer");monkeypatch.setattr(codegen,"run_container",lambda *args:0)
    d=view(c,rid);post(c,"/"+rid+"/validate",{"version":d["version"],"action":"validate","comment":"Submit reviewed revision"},202)
    for _ in range(200):
        d=view(c,rid)
        if d["state"] not in {"validating","publishing"}:break
        time.sleep(.03)
    assert d["state"]=="engineering",d
    assert d["publication"]["ci_trigger"]["status"]=="requested"
    login(c,"engineering");d=view(c,rid)
    r=c.get(API+"/"+rid+"/ci");assert r.status_code==200,r.text;assert r.json()["feature"]["status"]=="pending"
    payload={"version":d["version"],"action":"approve","comment":"Reviewed exact evidence","checks":d["checklist"]}
    post(c,"/"+rid+"/decision",payload,409)
    post(c,"/"+rid+"/ci-release",{"version":d["version"],"action":"prepare","comment":"Attempt early merge"},403)
    hub.feature_state="failed";post(c,"/"+rid+"/decision",payload,409)
    hub.feature_state="passed"
    for role in ["engineering","qa","security_reviewer","product_owner","release"]:
        login(c,role);d=view(c,rid)
        if role=="release":
            post(c,"/"+rid+"/ci-release",{"version":d["version"],"action":"prepare","comment":"Attempt before approval"},409)
        post(c,"/"+rid+"/decision",{"version":d["version"],"action":"approve","comment":"Verified exact CI and source evidence","checks":d["checklist"]})
    d=view(c,rid);assert d["release_ready"]
    assert all(d["decisions"][role]["ci"]["status"]=="passed" for role in ["engineering","qa","security","product_owner","release"])
    assert c.get(API+"/"+rid+"/ci").json()["can_release"]
    post(c,"/"+rid+"/ci-release",{"version":d["version"],"action":"prepare","comment":"Ready for GitHub review"})
    d=view(c,rid);hub.approved=True
    post(c,"/"+rid+"/ci-release",{"version":d["version"],"action":"merge","comment":"Merge reviewed protected branch"})
    hub.main_state="passed"
    assert c.get(API+"/"+rid+"/ci").json()["artifact"]["status"]=="available"
    assert c.get(API+"/"+rid+"/evidence").json()["ci_release"]["state"]=="merged"
