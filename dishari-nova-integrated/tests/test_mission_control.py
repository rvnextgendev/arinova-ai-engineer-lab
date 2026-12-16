"""Navigation data remains read-only, real and administrator-scoped."""
import json
import time
import pytest
from fastapi.testclient import TestClient
from factory.app import app
from factory import codegen, demo_auth, requirement_review

BASE = "http://127.0.0.1:8795"
PATH = "/api/mission-control/summary"
HEADERS = {"Origin": BASE}
LIVE_ID, OLD_ID = "a"*32, "b"*32


@pytest.fixture
def mission_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DISHARI_DEMO_LOGIN", "1")
    monkeypatch.setenv("DISHARI_REVIEW_MODE", "1")
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB", str(tmp_path/"auth.db"))
    monkeypatch.setenv("DISHARI_APPROVAL_DB", str(tmp_path/"approval.db"))
    monkeypatch.setattr(codegen, "ROOT", tmp_path/"jobs")
    now = time.time()
    live = {"id":LIVE_ID,"status":"running","stage":"generate","started_at":now-20,
            "repository":"calculator","approval_id":"draft-id","requirements":"private requirement",
            "files":{"private.py":"private source"},"live_log":"private log",
            "events":[{"message":"private evidence"}],"harness":{"validation":"pending"}}
    monkeypatch.setattr(codegen,"JOBS",{LIVE_ID:live, "c"*32:{"id":"c"*32,"status":"passed","stage":"passed","started_at":now-100,"finished_at":now-80,"harness":{"validation":"passed"}}})
    archive_path = codegen.ROOT/"history"
    archive_path.mkdir(parents=True)
    (archive_path/(OLD_ID+".json")).write_text(json.dumps({"id":OLD_ID,"status":"running","stage":"generate","started_at":now-300,"repository":"archived demo"}),encoding="utf-8")
    with requirement_review.db() as db:
        db.executemany("INSERT INTO drafts VALUES (?, '{}', '{}', 1, ?)",
                       [("p1","pending"),("p2","pending"),("a1","approved"),("c1","consumed")])
    demo_auth._attempts.clear()
    with TestClient(app,base_url=BASE,client=("127.0.0.1",1234)) as client:
        yield client
    demo_auth._attempts.clear()


def sign_in(client, role):
    assert client.post("/api/demo-auth/login",json={"username":role,"password":role},headers=HEADERS).status_code==200


def test_live_counts_and_archived_selection(mission_client):
    c=mission_client
    assert c.get(PATH).status_code==401
    sign_in(c,"admin")
    r=c.get(PATH,params={"selected":LIVE_ID})
    assert r.status_code==200,r.text
    d=r.json()
    assert d["active_jobs"]==1 and d["pending_approvals"]==2 and d["approved_drafts"]==1
    assert d["session_jobs"][0]["id"]==LIVE_ID
    assert d["selected_job"]["stage"]=="generate" and d["selected_job"]["approval_recorded"] is True
    assert d["selected_job"]["elapsed_seconds"]>=20
    for marker in ("private requirement","private source","private log","private evidence","draft-id"):
        assert marker not in r.text
    old=c.get(PATH,params={"selected":OLD_ID}).json()
    assert old["selected_job"]["archived"] is True and old["selected_job"]["status"]=="interrupted"
    assert old["active_jobs"]==1
    assert c.get(PATH,params={"selected":"../other"}).status_code==400
    assert c.get(PATH,params={"selected":"d"*32}).json()["selected_job"] is None
    assert c.post(PATH,json={},headers=HEADERS).status_code==405


@pytest.mark.parametrize("role",["manager","management","developer","qa","devops","release"])
def test_private_job_counts_denied_to_restricted_roles(mission_client,role):
    sign_in(mission_client,role)
    assert mission_client.get(PATH,params={"selected":LIVE_ID,"role":"admin"}).status_code==403
    assert mission_client.get("/api/cost-intelligence/role-summary").status_code==200
