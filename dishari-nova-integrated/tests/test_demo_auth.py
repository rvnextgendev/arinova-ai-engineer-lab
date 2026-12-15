from fastapi import FastAPI
from fastapi.testclient import TestClient
from factory import demo_auth as auth

def test_demo_auth_security(tmp_path, monkeypatch):
    monkeypatch.setenv("DISHARI_DEMO_LOGIN","1")
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB",str(tmp_path/"auth.db"))
    monkeypatch.setattr(auth,"local",lambda request: True)
    auth._attempts.clear()
    app=FastAPI()
    app.include_router(auth.router)
    app.middleware("http")(auth.guard)
    @app.get("/")
    def home(): return {"home":True}
    @app.post("/api/work")
    def work(): return {"ok":True}
    c=TestClient(app)
    headers={"Origin":"http://testserver"}
    assert c.get("/api/demo-auth/me").status_code==401
    assert c.post("/api/demo-auth/login",json={"username":"admin","password":"admin"}).status_code==403
    def login(name,password):
        return c.post("/api/demo-auth/login",json={"username":name,"password":password},headers=headers)
    assert login("admin","wrong").status_code==401
    assert login("manager","manager").status_code==200
    assert c.get("/api/demo-auth/me").json()["role"]=="manager"
    assert c.post("/api/work",headers=headers).status_code==403
    assert login("admin","admin").status_code==200
    assert c.post("/api/work").status_code==403
    assert c.post("/api/work",headers=headers).status_code==200
    assert c.post("/api/demo-auth/logout",headers=headers).status_code==200
    assert c.post("/api/work",headers=headers).status_code==401
    monkeypatch.setenv("DISHARI_DEMO_LOGIN","0")
    assert c.post("/api/work").status_code==200
