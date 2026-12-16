"""Policy selection and approval binding; mocked model discovery, no real LLM calls."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from factory import codegen, demo_auth, model_routing as r, model_routing_api as api, requirement_review as review
from factory.rtf import RTF

BASE = "http://127.0.0.1:8795"
HEADERS={"Origin":BASE,"X-Model-Routing":"1","X-Requirement-Review":"1"}
SMALL, CODE="llama3.2:3b","qwen2.5-coder:7b"


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.setenv("DISHARI_ROUTING_DB",str(tmp_path/"routing.db"))
    monkeypatch.setenv("DISHARI_APPROVAL_DB",str(tmp_path/"approvals.db"))
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB",str(tmp_path/"auth.db"))
    monkeypatch.setenv("DISHARI_REVIEW_MODE","1")
    monkeypatch.setenv("DISHARI_DEMO_LOGIN","1")
    monkeypatch.setattr(r,"installed_models",lambda:[SMALL,CODE])
    monkeypatch.setattr(codegen,"ROOT",tmp_path/"jobs")
    monkeypatch.setattr(codegen,"JOBS",{})
    demo_auth._attempts.clear()
    app=FastAPI()
    app.middleware("http")(demo_auth.guard)
    for router in [api.router,review.router,demo_auth.router,codegen.router]:
        app.include_router(router)
    with TestClient(app,base_url=BASE,client=("127.0.0.1",1234)) as c:
        yield c
    demo_auth._attempts.clear()


def login(c,role):
    assert c.post("/api/demo-auth/login",json={"username":role,"password":role},headers=HEADERS).status_code==200


def test_route_rules_and_switch_constraints(store):
    version,p=r.current()
    assert version==0 and not p.enabled
    assert r.resolve("Create calculator",SMALL,True)==(SMALL,None)
    p.enabled=True
    assert r.save(0,p,"admin")==1
    selected,route=r.resolve("Create a calculator",SMALL,True)
    assert selected==CODE and route["eligible_models"]==[CODE,SMALL]
    assert r.next_model(route,CODE,0,"validation_failed",[CODE,SMALL])==SMALL
    assert r.next_model(route,CODE,1,"validation_failed",[CODE,SMALL]) is None
    assert r.next_model(route,CODE,0,"preflight_failed",[CODE,SMALL]) is None
    assert r.next_model(route,CODE,0,"validation_failed",[CODE]) is None
    assert r.resolve("Create a calculator",SMALL,False)[1]["eligible_models"]==[CODE]
    assert r.plan("explain python",p,[SMALL,CODE],1)["selected_model"]==SMALL
    assert r.plan("Create calculator",p,[SMALL],1)["selected_model"]==SMALL
    with pytest.raises(ValueError,match="No installed"):
        r.plan("Create calculator",p,["unapproved"],1)
    with pytest.raises(ValueError,match="changed"):
        r.save(0,p,"admin")
    assert r.versioned(1)==p


def test_api_access_and_preview(store):
    c=store
    assert c.get("/api/model-routing/policy").status_code==401
    login(c,"developer")
    assert c.get("/api/model-routing/policy").status_code==403
    assert c.post("/api/model-routing/policy",json={},headers=HEADERS).status_code==403
    login(c,"admin")
    data=c.get("/api/model-routing/policy").json()
    p=data["policy"];p["enabled"]=True
    body={"expected_version":0,"policy":p}
    assert c.post("/api/model-routing/policy",json=body,headers={"Origin":BASE}).status_code==403
    assert c.post("/api/model-routing/policy",json=body,headers=HEADERS).status_code==200
    result=c.post("/api/model-routing/preview",json={"requirement":"Create calculator","policy":p},headers=HEADERS)
    assert result.status_code==200 and result.json()["simulation"]
    assert result.json()["route"]["eligible_models"]==[CODE,SMALL]
    assert c.post("/api/model-routing/policy",json=body,headers=HEADERS).status_code==409
    p["rules"][-1]["enabled"]=False
    assert c.post("/api/model-routing/policy",json={"expected_version":1,"policy":p},headers=HEADERS).status_code==422


def test_approved_draft_freezes_policy_and_rejects_mutation(store,monkeypatch):
    c=store
    login(c,"admin")
    p=r.default_policy();p.enabled=True;r.save(0,p,"admin")
    monkeypatch.setattr(review,"normalize",lambda text,model:RTF(role="Developer",task=text,format=["Python"],clarifications=[]))
    response=c.post("/api/requirement-review/draft",json={"requirements":"Create calculator","model":"auto"},headers=HEADERS)
    assert response.status_code==200,response.text
    d=response.json()
    assert d["config"]["model"]==CODE and d["model_route"]["policy_version"]==1
    approved=c.post("/api/requirement-review/"+d["id"]+"/decision",json={"version":d["version"],"spec":d["spec"],"approve":True},headers=HEADERS)
    assert approved.status_code==200
    p.enabled=False;r.save(1,p,"admin")
    req=codegen.Requirement(**d["config"],approval_id=d["id"])
    with pytest.raises(Exception) as exc:
        review.consume(req.model_copy(update={"model":SMALL}),include_routing=True)
    assert exc.value.status_code==409
    spec,route=review.consume(req,include_routing=True)
    assert route==d["model_route"] and route["eligible_models"]==[CODE,SMALL]
    assert spec==d["spec"]


def test_real_switch_function_changes_worker_model_and_records_evidence(store,monkeypatch):
    p=r.default_policy()
    route=r.plan("Create calculator",p,[SMALL,CODE],3)
    job={"id":"a"*32,"model":CODE,"model_route":route,"model_switches":0,"events":[],
         "fallback":True,"engine_attempts":1,"max_engine_attempts":2}
    assert codegen.apply_model_switch(job,"generation_failed") is True
    assert job["model"]==SMALL and job["model_switches"]==1
    assert job["events"][0]["from_model"]==CODE and job["events"][0]["to_model"]==SMALL
    assert codegen.apply_model_switch(job,"validation_failed") is None
    job.update(model=CODE,model_switches=0,engine_attempts=2)
    assert codegen.apply_model_switch(job,"generation_failed") is None
    assert job["model"]==CODE
