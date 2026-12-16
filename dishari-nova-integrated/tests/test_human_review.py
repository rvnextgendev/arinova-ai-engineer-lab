"""Role gates and immutable review workflow; Docker outcomes explicitly stubbed."""
import json
import time
import pytest
from fastapi.testclient import TestClient
from factory.app import app
from factory import codegen, demo_auth, human_review, requirement_review

BASE="http://127.0.0.1:8795"
HEADERS={"Origin":BASE,"X-Nova-Human-Review":"1"}
API="/api/human-review"
IDENT="a"*32
APPROVAL="b"*32

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("DISHARI_DEMO_LOGIN","1")
    monkeypatch.setenv("DISHARI_REVIEW_MODE","1")
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB",str(tmp_path/"auth.db"))
    monkeypatch.setenv("DISHARI_APPROVAL_DB",str(tmp_path/"approval.db"))
    monkeypatch.setenv("DISHARI_HUMAN_REVIEW_DB",str(tmp_path/"review.db"))
    monkeypatch.setenv("DISHARI_GITHUB_OWNER","example")
    monkeypatch.setattr(codegen,"ROOT",tmp_path/"jobs")
    monkeypatch.setattr(codegen,"JOBS",{})
    root=codegen.ROOT/IDENT;root.mkdir(parents=True)
    (root/"calculator.py").write_text("def divide(a,b): return a/b\n",encoding="utf-8")
    (root/"test_calculator.py").write_text("import unittest\n",encoding="utf-8")
    cfg={"requirements":"Create calculator. Acceptance contract: calculator-four-ops.","mode":"local",
         "repository":"calculator-four-ops-demo","base_branch":"main","model":"fixture","engine":"direct"}
    spec={"role":"Developer","task":"Create four operations","format":["Python"],"clarifications":[]}
    with requirement_review.db() as c:
        c.execute("INSERT INTO drafts VALUES (?,?,?,?,?)",(APPROVAL,json.dumps(cfg),json.dumps(spec),2,"consumed"))
    codegen.JOBS[IDENT]={"id":IDENT,"mode":"local","status":"passed","stage":"passed","started_at":time.time()-1,
                        "finished_at":time.time(),"model":"fixture","engine":"direct","repository":cfg["repository"],
                        "approval_id":APPROVAL,"approved_rtf":spec,"events":[],"digest":codegen.source_digest(root),
                        "harness":{"acceptance":{"status":"passed"}}}
    demo_auth._attempts.clear()
    with TestClient(app,base_url=BASE,client=("127.0.0.1",12345)) as c: yield c
    demo_auth._attempts.clear()

def login(c,role):
    r=c.post("/api/demo-auth/login",json={"username":role,"password":role},headers=HEADERS)
    assert r.status_code==200,r.text

def post(c,path,obj,want=200):
    r=c.post(API+path,json=obj,headers=HEADERS)
    assert r.status_code==want,r.text
    return r.json()

def view(c,ident):
    r=c.get(API+"/"+ident);assert r.status_code==200,r.text
    return r.json()

def create(c):
    return post(c,"/code",{"job_id":IDENT,"title":"Calculator review","comment":"Check approved calculations"},201)

def wait(c,ident):
    for _ in range(100):
        d=view(c,ident)
        if d["state"]!="validating": return d
        time.sleep(.03)
    pytest.fail("Validation did not finish")

def test_exact_revision_and_role_gated_delivery(client,monkeypatch):
    c=client
    assert c.get(API).status_code==401
    login(c,"admin")
    case=create(c);rid=case["id"]
    assert c.get("/api/codegen/jobs/"+IDENT).json()["human_review_delivery"]=="blocked"
    assert c.post("/api/codegen/jobs/"+IDENT+"/deliver",json={"approve":True,"repository":"test"},headers=HEADERS).status_code==409
    login(c,"manager")
    assert c.get(API+"/"+rid).json().get("files") is None
    post(c,"/"+rid+"/edit",{"version":case["version"],"files":{"calc.py":"x=2"},"comment":"Wrong role"},403)
    login(c,"developer")
    assert c.get("/api/codegen/jobs/"+IDENT).status_code==403
    original=view(c,rid)
    files={**original["files"],"calculator.py":"def divide(a,b):\n    if b==0: raise ValueError()\n    return a/b\n"}
    post(c,"/"+rid+"/edit",{"version":original["version"],"files":{"../escape.py":"x=1"},"comment":"Unsafe path"},422)
    edit=post(c,"/"+rid+"/edit",{"version":original["version"],"files":files,"comment":"Handle divide by zero"})
    assert (codegen.ROOT/IDENT/"calculator.py").read_text()=="def divide(a,b): return a/b\n"
    assert view(c,rid)["original"]==original["files"]
    assert c.get(API+"/"+rid+"/export").headers["content-type"]=="application/zip"
    post(c,"/"+rid+"/edit",{"version":original["version"],"files":files,"comment":"Stale update"},409)
    calls=[]
    def validate(job,phase,script,args,network):
        assert network=="none"
        assert (codegen.ROOT/job["id"]/"calculator.py").read_text()==files["calculator.py"]
        calls.append(phase)
        return 0
    monkeypatch.setattr(codegen,"run_container",validate)
    task=post(c,"/"+rid+"/validate",{"version":edit["version"],"action":"validate","comment":"Ready for independent checks"},202)
    ready=wait(c,rid)
    assert ready["state"]=="qa" and calls==["evaluate","acceptance"]
    child=codegen.JOBS[ready["validation_job"]]
    with pytest.raises(Exception): human_review.delivery_guard(child)
    post(c,"/"+rid+"/decision",{"version":ready["version"],"action":"approve","comment":"Developer cannot approve QA"},403)
    login(c,"qa")
    qa=view(c,rid)
    assert qa["validation"]["source_integrity"]=="passed"
    post(c,"/"+rid+"/decision",{"version":qa["version"],"action":"approve","comment":"Reviewed independent evidence"})
    for role,state in [("admin","security"),("devops","devops"),("release","release")]:
        login(c,role)
        d=view(c,rid);assert d["state"]==state
        post(c,"/"+rid+"/decision",{"version":d["version"],"action":"approve","comment":"Reviewed and approved evidence"})
    login(c,"admin")
    d=view(c,rid);assert d["state"]=="approved" and d["delivery_ready"]
    human_review.delivery_guard(child)
    assert human_review.gate_status(codegen.JOBS[IDENT])=="blocked"
    assert human_review.gate_status(child)=="approved"
    assert c.get("/api/codegen/jobs/"+child["id"]).json()["human_review_delivery"]=="approved"
    (codegen.ROOT/child["id"]/"calculator.py").write_text("changed after validation",encoding="utf-8")
    r=c.post("/api/codegen/jobs/"+child["id"]+"/deliver",json={"approve":True,"repository":"review-demo"},headers=HEADERS)
    assert r.status_code==502 and "Source changed after evaluation" in str(child["events"])

def test_failed_validation_and_operational_task(client,monkeypatch):
    c=client;login(c,"admin");case=create(c);rid=case["id"]
    task=post(c,"/task",{"kind":"budget","title":"Budget decision","evidence":"Estimate exceeds policy","priority":"high"},201)
    login(c,"qa")
    assert c.get(API+"/"+task["id"]).status_code==403
    login(c,"manager")
    d=view(c,task["id"])
    post(c,"/"+task["id"]+"/decision",{"version":d["version"],"action":"approve","comment":"Review cost with owner"})
    assert view(c,task["id"])["state"]=="resolved"
    login(c,"developer")
    d=view(c,rid)
    monkeypatch.setattr(codegen,"run_container",lambda *args:1)
    post(c,"/"+rid+"/validate",{"version":d["version"],"action":"validate","comment":"Run test checks"},202)
    d=wait(c,rid);assert d["state"]=="developer" and d["validation"]["syntax_and_unit_tests"]=="failed"
    assert human_review.gate_status(codegen.JOBS[d["validation_job"]])=="blocked"
    assert c.post(API+"/"+rid+"/edit",json={"version":d["version"],"files":d["files"],"comment":"No CSRF token"},headers={"Origin":BASE}).status_code==403


def test_bound_draft_requires_exact_pm_approval(client):
    c=client
    login(c,"admin")
    draftid="c"*32
    req=codegen.Requirement(requirements="Create Python calculator",mode="local",normalize_rtf=True,model="fixture",approval_id=draftid)
    spec={"role":"Developer","task":"Create Python calculator","format":["Python"],"clarifications":[]}
    with requirement_review.db() as db:
        db.execute("INSERT INTO drafts VALUES (?,?,?,?,?)",(draftid,requirement_review.canonical(req),json.dumps(spec),1,"approved"))
    task=post(c,"/task",{"kind":"requirement","title":"PM requirement gate","evidence":"Review exact task",
                         "evidence_ref":draftid,"bind_draft":True},201)
    with pytest.raises(Exception): requirement_review.consume(req)
    login(c,"manager")
    d=view(c,task["id"])
    post(c,"/"+task["id"]+"/decision",{"version":d["version"],"action":"approve","comment":"Confirmed current requirements"})
    updated={**spec,"task":"Create changed calculator"}
    with requirement_review.db() as db:
        db.execute("UPDATE drafts SET spec=? WHERE id=?",(json.dumps(updated),draftid))
    with pytest.raises(Exception): requirement_review.consume(req)
    with requirement_review.db() as db:
        db.execute("UPDATE drafts SET spec=? WHERE id=?",(json.dumps(spec),draftid))
    assert requirement_review.consume(req)["task"]==spec["task"]
