"""RTCOEF schema, approval, timeout and generation regression (local fixtures)."""
import json
import urllib.error
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from factory import codegen, requirement_review, rtf
from test_costar import client, create, decide, API, HEADERS, HUMAN, ORIGINAL, RTF_SPEC, COSTAR_SPEC

SPEC = {**RTF_SPEC, "context": "Local arithmetic utility",
        "objective": "Correct finite-number addition",
        "examples": ["2 + 3 -> 5", "True -> TypeError"]}


@pytest.fixture
def rtclient(client, monkeypatch):
    monkeypatch.setattr(requirement_review, "normalize_rtcoef", Mock(return_value=rtf.RTCOEF(**SPEC)))
    return client


def test_normalization_and_original_authority():
    complete = Mock(side_effect=["invalid", json.dumps(SPEC)])
    spec = rtf.normalize_rtcoef(ORIGINAL, "local", complete)
    assert spec.model_dump() == SPEC and complete.call_count == 2
    assert "Previous output was invalid" in complete.call_args.args[0]
    assert "do not invent expected behavior" in complete.call_args.args[0]
    prompt = rtf.generation_prompt(ORIGINAL, spec)
    assert prompt.startswith("Original requirement (authoritative):\n" + ORIGINAL)
    assert "RTCOEF" in prompt and "not an independent acceptance contract" in prompt
    assert all(v in prompt for v in SPEC["examples"])
    assert rtf.RTCOEF(**{**SPEC, "examples": []}).examples == []


@pytest.mark.parametrize("patch", [{"context": " "}, {"objective": ""}, {"examples": "not a list"},
                                  {"examples": [True]}, {"examples": [" "]},
                                  {"examples": ["x"*1001]}, {"examples": ["x"]*21},
                                  {"unknown": True}])
def test_strict_schema(patch):
    with pytest.raises(ValidationError):
        rtf.RTCOEF(**{**SPEC, **patch})


def test_real_normalizer_schema_metering(monkeypatch):
    from factory import cost_intelligence
    recorder = Mock()
    monkeypatch.setattr(cost_intelligence, "record_ollama", recorder)
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.read.return_value = json.dumps({"response": json.dumps(SPEC)}).encode()
    opener = Mock(return_value=response)
    monkeypatch.setattr(rtf.urllib.request, "urlopen", opener)
    assert rtf.normalize_rtcoef(ORIGINAL, "local").model_dump() == SPEC
    assert json.loads(opener.call_args.args[0].data)["format"] == rtf.RTCOEF.model_json_schema()
    assert recorder.call_args.args[1] == "requirement_rtcoef"


def test_create_resume_revise_exact_consume(rtclient):
    d = create(rtclient, "rtcoef")
    assert d["config"]["framework"] == "rtcoef" and d["spec"] == SPEC
    assert rtclient.get(API + "/" + d["id"]).json()["spec"] == SPEC
    saved = decide(rtclient, d, {**SPEC, "examples": []}, approve=False).json()
    assert saved["spec"]["examples"] == []
    assert decide(rtclient, d).status_code == 409
    assert decide(rtclient, saved).status_code == 200
    req = codegen.Requirement(**d["config"], approval_id=d["id"])
    for framework in ("rtf", "costar"):
        with pytest.raises(HTTPException) as ex:
            requirement_review.consume(req.model_copy(update={"framework": framework}))
        assert ex.value.status_code == 409
    assert requirement_review.consume(req) == saved["spec"]
    with pytest.raises(HTTPException):
        requirement_review.consume(req)


def test_framework_and_clarification_gates(rtclient):
    d = create(rtclient, "rtcoef")
    for other in (RTF_SPEC, COSTAR_SPEC):
        assert decide(rtclient, d, other).status_code == 409
    assert decide(rtclient, d, {**SPEC, "objective": ""}).status_code == 422
    assert decide(rtclient, d, {**SPEC, "clarifications": ["Confirm input rules"]}).status_code == 409
    for framework in ("rtf", "costar"):
        other = create(rtclient, framework)
        assert decide(rtclient, other, SPEC).status_code == 409


@pytest.mark.parametrize("change", [{"objective": "Changed outcome"}, {"context": "Changed context"},
                                    {"examples": ["Changed scenario"]}])
def test_pm_binds_all_rtcoef_fields(rtclient, change):
    d = create(rtclient, "rtcoef")
    criteria = ["Independent acceptance scenarios"]
    result = rtclient.post("/api/human-review/task", json={"kind":"requirement", "title":"RTCOEF scope",
        "evidence":"Exact scope", "evidence_ref":d["id"], "bind_draft":True,
        "workflow":"governed", "criteria":criteria}, headers=HUMAN)
    assert result.status_code == 201, result.text
    rid = result.json()["id"]
    assert rtclient.post("/api/demo-auth/login", json={"username":"manager","password":"manager"}, headers=HUMAN).status_code == 200
    case = rtclient.get("/api/human-review/" + rid).json()
    assert case["requirement"]["spec"] == SPEC and case["criteria"] == criteria
    approved = rtclient.post("/api/human-review/" + rid + "/decision", json={"version":case["version"],
        "action":"approve","comment":"Reviewed exact scope","checks":criteria}, headers=HUMAN)
    assert approved.status_code == 200, approved.text
    assert rtclient.post("/api/demo-auth/login", json={"username":"admin","password":"admin"}, headers=HUMAN).status_code == 200
    assert decide(rtclient, d, {**SPEC, **change}).status_code == 200
    req = codegen.Requirement(**d["config"], approval_id=d["id"])
    with pytest.raises(HTTPException):
        requirement_review.consume(req)


@pytest.mark.parametrize("error", [TimeoutError("timeout"), urllib.error.URLError(TimeoutError("timeout"))])
def test_timeout_has_no_partial_draft_and_allows_retry(rtclient, monkeypatch, error):
    monkeypatch.setattr(requirement_review, "normalize_rtcoef", rtf.normalize_rtcoef)
    opener = Mock(side_effect=error)
    monkeypatch.setattr(rtf.urllib.request, "urlopen", opener)
    cfg = {"requirements": ORIGINAL, "framework": "rtcoef", "model": "llama3.2:3b"}
    reply = rtclient.post(API+"/draft", json=cfg, headers=HEADERS)
    assert reply.status_code == 504 and "RTCOEF" in reply.json()["detail"]
    assert opener.call_count == 1
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM audit").fetchone()[0] == 0
    result = Mock()
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=False)
    result.read.return_value = json.dumps({"response": json.dumps(SPEC)}).encode()
    opener.side_effect = None
    opener.return_value = result
    reply = rtclient.post(API+"/draft", json=cfg, headers=HEADERS)
    assert reply.status_code == 200 and reply.json()["spec"] == SPEC


def test_invalid_provider_response(rtclient):
    requirement_review.normalize_rtcoef.side_effect = ValueError("Invalid response")
    reply = rtclient.post(API+"/draft", json={"requirements": ORIGINAL, "framework":"rtcoef"}, headers=HEADERS)
    assert reply.status_code == 503 and "RTCOEF" in reply.json()["detail"]
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0


def test_approved_rtcoef_job_reuses_saved_spec_and_contract(rtclient, tmp_path, monkeypatch):
    d = create(rtclient, "rtcoef")
    assert decide(rtclient, d).status_code == 200
    monkeypatch.setattr(codegen, "ROOT", tmp_path / "jobs")
    monkeypatch.setattr(codegen, "JOBS", {})
    monkeypatch.setattr(codegen, "models", lambda: {"models": ["llama3.2:3b"]})
    class DeferredThread:
        def __init__(self, *args, **kwargs): pass
        def start(self): pass
    monkeypatch.setattr(codegen, "threading", SimpleNamespace(Thread=DeferredThread))
    response = rtclient.post("/api/codegen/jobs", json={**d["config"], "approval_id": d["id"]}, headers=HEADERS)
    assert response.status_code == 202, response.text
    job = codegen.JOBS[response.json()["id"]]
    assert job["framework"] == "rtcoef" and job["approved_rtf"] == SPEC
    monkeypatch.setattr(codegen.harness, "preflight", lambda *args: {"docker": "passed"})
    independent = Mock(return_value=(None, None))
    monkeypatch.setattr(codegen.v04, "acceptance", independent)
    monkeypatch.setattr(rtf, "normalize_rtcoef", Mock(side_effect=AssertionError("Unexpected LLM call")))
    captured = []
    real_prompt = rtf.generation_prompt
    def capture(original, spec):
        assert isinstance(spec, rtf.RTCOEF)
        captured.append(real_prompt(original, spec))
        return captured[-1]
    monkeypatch.setattr(rtf, "generation_prompt", capture)
    monkeypatch.setattr(codegen, "run_container", Mock(return_value=1))
    codegen.execute(job, ORIGINAL)
    assert captured and job["rtf"] == SPEC
    assert any("RTCOEF schema validated" in str(e) for e in job["events"])
    independent.assert_called_once_with(d["config"]["repository"], ORIGINAL)
    rtf.normalize_rtcoef.assert_not_called()


def test_ui_exposes_rtcoef_and_keeps_examples_advisory(rtclient):
    page = rtclient.get("/requirement-review").text
    assert '<option value="rtcoef">' in page and 'id="rtcoefExamples"' in page
    assert 'not an independent acceptance contract' in page
    assert 'RTCOEF schema validated' in page
    review = rtclient.get("/human-review").text
    assert "Examples (advisory)" in review and "Framework: RTCOEF" in review
