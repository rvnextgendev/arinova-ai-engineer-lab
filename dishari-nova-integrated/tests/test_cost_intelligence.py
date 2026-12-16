import io
import json
from pathlib import Path
import time
import uuid

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from factory import cost_intelligence as c
from factory import observability_export as exporter
from factory import codegen
from factory.app import app, Ollama
from factory.telemetry import emit


def test_empty_partial_and_price_history():
    assert c.summary()["totals"]["input_tokens"] is None
    assert c.summary()["totals"]["known_cost_usd"] is None
    c.record_ollama("test","rtf",{"prompt_eval_count":500,"eval_count":200},10)
    assert c.summary()["totals"]["known_cost_usd"] is None
    c.set_price("ollama","test","2","4")
    c.record_ollama("test","rtf",{"prompt_eval_count":500,"eval_count":200},10)
    c.set_price("ollama","test","4","8")
    c.record_ollama("test","rtf",{"prompt_eval_count":500,"eval_count":200},10)
    c.record_ollama("test","rtf",{"prompt_eval_count":True,"eval_count":-1},10,"failed")
    result=c.summary()
    assert result["totals"]["calls"] == 4
    assert result["totals"]["input_tokens"] == 1500
    assert result["totals"]["output_tokens"] == 600
    assert result["totals"]["priced_calls"] == 2
    assert result["totals"]["unpriced_calls"] == 2
    assert result["totals"]["known_cost_usd"] == pytest.approx(.0054)
    assert c.pricing()[0]["input_rate"] == "4"
    assert sorted(r["cost_usd"] for r in result["recent"] if r["cost_usd"] is not None) == pytest.approx([.0018,.0036])


def test_zero_is_explicit_and_budget_incomplete():
    c.set_budget(.01)
    assert c.summary()["budget"]["status"] == "incomplete"
    c.set_price("ollama","local",0,0)
    c.record_ollama("local","embed",{"prompt_eval_count":100},50,embedding=True)
    assert c.summary()["totals"]["known_cost_usd"] == 0
    assert c.summary()["budget"]["status"] == "below_threshold"
    c.record_ollama("local","other",{},30,"failed")
    assert c.summary()["budget"]["status"] == "incomplete"
    c.set_price("cloud","other","100","200")
    c.record("cloud","other","test",1000,2000,50)
    assert c.summary()["budget"]["status"] == "threshold_reached"


def test_job_correlation_and_open_approval_usage():
    approval, job, another, request = [uuid.uuid4().hex for _ in range(4)]
    with c.correlate(approval_id=approval,request_id=request):
        c.record_ollama("test","requirement_rtf",{"prompt_eval_count":12,"eval_count":5},20)
    with c.correlate(job_id=job,approval_id=approval):
        c.record_ollama("test","codegen",{"prompt_eval_count":20,"eval_count":10},30)
    with c.correlate(job_id=another):
        c.record_ollama("test","codegen",{"prompt_eval_count":40,"eval_count":30},30)
    assert c.job_summary(job,approval)["input_tokens"] == 32
    assert c.job_summary(job,approval)["calls"] == 2
    assert c.job_summary(another)["input_tokens"] == 40
    assert c.job_summary(uuid.uuid4().hex)["known_cost_usd"] is None
    assert c.context() == {}


def test_direct_worker_retries_interrupted_and_noise():
    nonce=uuid.uuid4().hex
    def event(n,state,**kw):
        return ("NOVA_USAGE_"+nonce+" "+json.dumps({"attempt":n,"state":state,**kw})+"\n").encode()
    bad=b'NOVA_USAGE_other {"attempt":1,"state":"end","eval_count":99999}\n'
    output=io.BytesIO(bad+event(1,"start")+event(1,"end",ok=True,ms=10,prompt_eval_count=100,eval_count=30)+
                      event(1,"end",ok=True,ms=10,prompt_eval_count=999,eval_count=999)+event(2,"start"))
    ident=uuid.uuid4().hex
    c.record_worker_log(output,nonce,{"id":ident,"model":"test"},100,interrupted=True)
    row=c.job_summary(ident)
    assert row["calls"]==2
    assert row["input_tokens"]==100
    assert row["output_tokens"]==30
    assert row["operations"][1]["outcome"]=="interrupted"
    assert row["operations"][1]["input_tokens"] is None


def test_opaque_engine_attempt_unknown_even_when_passed(monkeypatch):
    ident=uuid.uuid4().hex
    monkeypatch.setattr(codegen,"run_container",lambda *a:0)
    codegen.generate({"id":ident,"model":"test","engine":"aider","events":[]},"Build calculator")
    data=c.job_summary(ident)
    assert data["calls"]==1
    assert data["input_tokens"] is None and data["known_cost_usd"] is None
    assert data["operations"][0]["source"]=="engine_usage_unavailable"


def test_actual_response_metadata_and_failure_isolation(monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request,"urlopen",lambda *a,**kw: io.BytesIO(
        b'{"response":"answer with evidence","prompt_eval_count":12,"eval_count":9}'))
    assert Ollama().answer("question","secret context") == "answer with evidence"
    row=c.summary()["recent"][0]
    assert (row["input_tokens"],row["output_tokens"]) == (12,9)
    assert "secret context" not in str(row)
    monkeypatch.setattr(c,"connect",lambda: (_ for _ in ()).throw(OSError("disk")))
    assert Ollama().answer("q","c") == "answer with evidence"


def test_provider_failure_is_not_zero(monkeypatch):
    import urllib.request
    def fail(*a,**kw): raise TimeoutError()
    monkeypatch.setattr(urllib.request,"urlopen",fail)
    with pytest.raises(TimeoutError):
        Ollama().answer("q","c")
    row=c.summary()["recent"][0]
    assert row["outcome"]=="failed" and row["input_tokens"] is None


def test_export_has_actual_counts_no_sensitive_labels():
    ident=uuid.uuid4().hex
    c.set_price("ollama","private-model",0,0)
    c.record("ollama","private-model","feature",10,2,12,job_id=ident)
    emit("codegen","direct","passed",100,ident)
    emit("request","GET /api/private/"+ident,"200",200,ident)
    body=exporter.prometheus_text()
    assert "nova_usage_input_tokens 10" in body
    assert "nova_usage_known_cost_usd 0.0" in body
    assert 'nova_retained_events{kind="codegen",outcome="passed"} 1' in body
    assert ident not in body and "private-model" not in body


def test_admin_and_review_security(monkeypatch):
    client=TestClient(app,base_url="http://127.0.0.1:8795",client=("127.0.0.1",1234))
    path="/api/cost-intelligence/"
    assert client.get(path+"summary").status_code==403
    monkeypatch.setenv("DISHARI_REVIEW_MODE","1")
    assert client.get(path+"summary").status_code==200
    rate={"provider":"ollama","model":"test","input_rate":1,"output_rate":2}
    assert client.post(path+"pricing",json=rate).status_code==403
    headers={"Origin":"http://127.0.0.1:8795","X-Nova-Observability":"1"}
    assert client.post(path+"pricing",json=rate,headers=headers).status_code==200
    assert client.post(path+"pricing",json={**rate,"input_rate":-1},headers=headers).status_code==422
    assert client.get(path+"jobs/"+"f"*32).status_code==404
    assert client.get("/observability-intelligence").status_code==200
    assert client.get("/").text.count('id="observabilityFrame"')==1
    monkeypatch.setenv("DISHARI_DEMO_LOGIN","1")
    assert client.get(path+"summary").status_code==401
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB",str(Path(c.os.environ["DISHARI_COST_DB"]).parent/"auth.db"))
    assert client.post("/api/demo-auth/login",json={"username":"manager","password":"manager"},headers=headers).status_code==200
    assert client.get(path+"summary").status_code==403
    assert client.post("/api/demo-auth/login",json={"username":"admin","password":"admin"},headers=headers).status_code==200
    assert client.get(path+"summary").status_code==200


def test_price_validation():
    for value in ("NaN","Infinity","-1"):
        with pytest.raises(ValueError):
            c.set_price("ollama","test",value,0)


def test_openai_compatible_response_and_idempotency():
    c.set_price("groq","model",1,2)
    ident=uuid.uuid4().hex
    for _ in range(2):
        c.record_openai_compatible("groq","model","future_agent",
            {"usage":{"prompt_tokens":123,"completion_tokens":45}},50,event_id=ident)
    result=c.summary()["totals"]
    assert result["calls"]==1
    assert result["input_tokens"]==123 and result["output_tokens"]==45
    assert result["known_cost_usd"]==pytest.approx(.000213)


def test_direct_worker_real_code_path_with_mocked_provider(tmp_path,monkeypatch,capsys):
    from factory.engines import DIRECT
    import sys, urllib.request
    nonce=uuid.uuid4().hex
    monkeypatch.setattr(sys,"argv",["worker","test","Create calculator",nonce])
    outputs=iter([
        {"message":{"content":"bad JSON"},"done":True,"done_reason":"stop","prompt_eval_count":45,"eval_count":7},
        {"message":{"content":json.dumps({"files":[{"path":"calculator.py","content":"def add(a,b): return a+b\n"},
             {"path":"test_calculator.py","content":"import unittest\nfrom calculator import add\nclass Test(unittest.TestCase):\n def test_add(self): self.assertEqual(add(2,3),5)\n"},{"path":"README.md","content":"Run python -m unittest discover -v."}]})},
             "done":True,"done_reason":"stop","prompt_eval_count":70,"eval_count":30}
    ])
    monkeypatch.setattr(urllib.request,"urlopen",lambda *a,**kw:io.BytesIO(json.dumps(next(outputs)).encode()))
    # Run the trusted direct worker body in a temporary workspace, with no Docker/network.
    exec(compile(DIRECT.replace("'/workspace'",repr(str(tmp_path))),"<direct-worker>","exec"),{})
    raw=capsys.readouterr().out
    assert (tmp_path/"calculator.py").is_file()
    ident=uuid.uuid4().hex
    c.record_worker_log(io.BytesIO(raw.encode()),nonce,{"id":ident,"model":"test"},10000)
    usage=c.job_summary(ident)
    assert usage["calls"]==2 and usage["input_tokens"]==115 and usage["output_tokens"]==37
    import subprocess
    result=subprocess.run([sys.executable,"-m","unittest","discover","-v"],cwd=tmp_path,capture_output=True,text=True)
    assert result.returncode==0 and "Ran 1 test" in result.stderr


def test_rtf_response_counts_and_draft_correlation(monkeypatch):
    from factory.rtf import normalize
    import urllib.request
    body={"response":json.dumps({"role":"Developer","task":"Create calculator","format":["Python"],"clarifications":[]}),
          "prompt_eval_count":51,"eval_count":15}
    monkeypatch.setattr(urllib.request,"urlopen",lambda *a,**kw:io.BytesIO(json.dumps(body).encode()))
    approval=uuid.uuid4().hex
    with c.correlate(approval_id=approval):
        assert normalize("Create calculator","test").task=="Create calculator"
    row=c.summary()["recent"][0]
    assert row["input_tokens"]==51 and row["output_tokens"]==15 and row["approval_id"]==approval
