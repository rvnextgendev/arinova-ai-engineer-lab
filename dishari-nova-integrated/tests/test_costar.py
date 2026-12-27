"""CO-STAR opt-in, exact approval binding and backward compatibility (no live LLM)."""
import json
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from factory import codegen, requirement_review, rtf
from factory.app import app

BASE = "http://127.0.0.1:8795"
HEADERS = {"Origin": BASE, "X-Requirement-Review": "1"}
HUMAN = {"Origin": BASE, "X-Nova-Human-Review": "1"}
API = "/api/requirement-review"
ORIGINAL = "Create addition.py, test_addition.py and README.md using Python 3.11; no network."
RTF_SPEC = {"role": "Python developer", "task": "Add two finite numbers; no network",
            "format": ["addition.py", "test_addition.py", "README.md"], "clarifications": []}
COSTAR_SPEC = {**RTF_SPEC, "context": "Local Python application",
               "style": "Standard library only", "tone": "Precise", "audience": "Developers and QA"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DISHARI_REVIEW_MODE", "1")
    monkeypatch.setenv("DISHARI_APPROVAL_DB", str(tmp_path / "approval.db"))
    monkeypatch.setenv("DISHARI_DEMO_LOGIN", "1")
    monkeypatch.setenv("DISHARI_DEMO_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.delenv("DISHARI_GOVERNED_PR", raising=False)
    monkeypatch.setattr(requirement_review, "normalize", Mock(return_value=rtf.RTF(**RTF_SPEC)))
    monkeypatch.setattr(requirement_review, "normalize_costar", Mock(return_value=rtf.COStar(**COSTAR_SPEC)))
    from factory import demo_auth
    demo_auth._attempts.clear()
    with TestClient(app, base_url=BASE, client=("127.0.0.1", 12345)) as c:
        assert c.post("/api/demo-auth/login", json={"username":"admin","password":"admin"}, headers=HUMAN).status_code == 200
        yield c
    demo_auth._attempts.clear()


def create(c, framework=None):
    cfg = {"requirements": ORIGINAL, "model": "llama3.2:3b", "repository": "addition-cicd-demo",
           "mode": "local", "engine": "direct"}
    if framework is not None:
        cfg["framework"] = framework
    response = c.post(API + "/draft", json=cfg, headers=HEADERS)
    assert response.status_code == 200, response.text
    return response.json()


def decide(c, d, spec=None, approve=True):
    return c.post(API + "/" + d["id"] + "/decision",
                  json={"version": d["version"], "spec": spec or d["spec"], "approve": approve},
                  headers=HEADERS)


def test_schema_and_retry():
    completion = Mock(side_effect=["invalid json", json.dumps(COSTAR_SPEC)])
    spec = rtf.normalize_costar(ORIGINAL, "local", completion)
    assert spec.model_dump() == COSTAR_SPEC
    assert completion.call_count == 2
    prompt = completion.call_args.args[0]
    assert "CO-STAR" in prompt and "Previous output was invalid" in prompt
    assert "task (Objective" in prompt and "format (Response" in prompt
    result = rtf.generation_prompt(ORIGINAL, spec)
    assert ORIGINAL in result and "CO-STAR" in result
    assert all(v in result for v in ["Local Python application", "Standard library only", "Precise", "Developers and QA"])


@pytest.mark.parametrize("patch", [{"context": " "}, {"style": 1}, {"audience": ""},
                                  {"tone": "x"*1001}, {"unexpected": True}])
def test_invalid_costar_schema(patch):
    with pytest.raises(ValidationError):
        rtf.COStar(**{**COSTAR_SPEC, **patch})


def test_ollama_uses_selected_schema_and_metering(monkeypatch):
    from factory import cost_intelligence
    recorder = Mock()
    monkeypatch.setattr(cost_intelligence, "record_ollama", recorder)
    result = Mock()
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=False)
    result.read.return_value = json.dumps({"response": json.dumps(COSTAR_SPEC)}).encode()
    opener = Mock(return_value=result)
    monkeypatch.setattr(rtf.urllib.request, "urlopen", opener)
    assert rtf.normalize_costar(ORIGINAL, "local").context == COSTAR_SPEC["context"]
    payload = json.loads(opener.call_args.args[0].data)
    assert payload["format"] == rtf.COStar.model_json_schema()
    assert recorder.call_args.args[1] == "requirement_costar"


def test_default_and_legacy_canonical_unchanged(client):
    d = create(client)
    assert "framework" not in d["config"]
    assert d["spec"] == RTF_SPEC
    requirement_review.normalize.assert_called_once()
    requirement_review.normalize_costar.assert_not_called()
    # Simulate a stored draft from before the framework key existed.
    req = codegen.Requirement(**d["config"], approval_id=d["id"])
    legacy = json.dumps(req.model_dump(exclude={"approval_id", "framework"}), sort_keys=True)
    assert requirement_review.canonical(req) == legacy
    assert decide(client, d).status_code == 200
    assert requirement_review.consume(req) == RTF_SPEC


def test_costar_create_load_save_and_exact_consume(client):
    d = create(client, "costar")
    assert d["config"]["framework"] == "costar" and d["spec"] == COSTAR_SPEC
    requirement_review.normalize_costar.assert_called_once()
    assert client.get(API + "/" + d["id"]).json()["spec"] == COSTAR_SPEC
    revised = {**COSTAR_SPEC, "audience": "QA and release manager"}
    saved = decide(client, d, revised, approve=False).json()
    assert saved["spec"] == revised
    assert decide(client, d).status_code == 409  # stale revision
    assert decide(client, saved).status_code == 200
    req = codegen.Requirement(**d["config"], approval_id=d["id"])
    with pytest.raises(HTTPException) as ex:
        requirement_review.consume(req.model_copy(update={"framework": "rtf"}))
    assert ex.value.status_code == 409
    assert requirement_review.consume(req) == revised
    with pytest.raises(HTTPException):
        requirement_review.consume(req)


def test_switching_framework_or_unresolved_clarifications_rejected(client):
    d = create(client, "costar")
    assert decide(client, d, RTF_SPEC).status_code == 409
    assert decide(client, d, {**COSTAR_SPEC, "clarifications": ["Specify input types"]}).status_code == 409
    assert decide(client, d, {**COSTAR_SPEC, "context": ""}).status_code == 422
    r = create(client)
    assert decide(client, r, COSTAR_SPEC).status_code == 409
    assert client.post(API + "/draft", json={"requirements": ORIGINAL, "framework": "unsupported"}, headers=HEADERS).status_code == 422


def test_pm_approval_bound_to_all_costar_fields(client):
    d = create(client, "costar")
    assert client.post("/api/demo-auth/login", json={"username":"admin","password":"admin"}, headers=HUMAN).status_code == 200
    criteria = ["Addition handles negative and decimal numbers"]
    intake = client.post("/api/human-review/task", json={"kind":"requirement", "title":"CO-STAR scope", "evidence":"Review exact approved scope", "evidence_ref":d["id"], "bind_draft":True,"workflow":"governed","criteria":criteria}, headers=HUMAN)
    assert intake.status_code == 201, intake.text
    rid = intake.json()["id"]
    assert client.post("/api/demo-auth/login", json={"username":"manager","password":"manager"}, headers=HUMAN).status_code == 200
    case = client.get("/api/human-review/" + rid).json()
    assert case["requirement"]["spec"] == COSTAR_SPEC
    approved = client.post("/api/human-review/" + rid + "/decision", json={"version":case["version"], "action":"approve", "comment":"Reviewed all CO-STAR fields", "checks":criteria}, headers=HUMAN)
    assert approved.status_code == 200, approved.text
    assert client.post("/api/demo-auth/login", json={"username":"admin","password":"admin"}, headers=HUMAN).status_code == 200
    assert decide(client, d, {**COSTAR_SPEC, "style":"Different conventions"}).status_code == 200
    req = codegen.Requirement(**d["config"], approval_id=d["id"])
    with pytest.raises(HTTPException):
        requirement_review.consume(req)
    with requirement_review.db() as db:
        db.execute("UPDATE drafts SET spec=? WHERE id=?", (json.dumps(COSTAR_SPEC), d["id"]))
    consumed, _, governed = requirement_review.consume(req, include_routing=True, include_lifecycle=True)
    assert governed and consumed == COSTAR_SPEC


def test_approved_costar_job_reaches_existing_generation_harness(client, tmp_path, monkeypatch):
    from types import SimpleNamespace

    d = create(client, "costar")
    assert decide(client, d).status_code == 200
    monkeypatch.setattr(codegen, "ROOT", tmp_path / "jobs")
    monkeypatch.setattr(codegen, "JOBS", {})
    monkeypatch.setattr(codegen, "models", lambda: {"models": ["llama3.2:3b"]})
    class DeferredThread:
        def __init__(self, *args, **kwargs): pass
        def start(self): pass
    monkeypatch.setattr(codegen, "threading", SimpleNamespace(Thread=DeferredThread))
    req = {**d["config"], "approval_id": d["id"]}
    # Use an existing worker fixture, never call Ollama/Docker/GitHub.
    req["engine"] = "openhands"
    # Changing the engine after approval must not be allowed.
    response = client.post("/api/codegen/jobs", json=req, headers=HEADERS)
    assert response.status_code == 409, response.text
    # Preserve the approved engine and exercise the actual job normalization.
    response = client.post("/api/codegen/jobs", json={**d["config"], "approval_id": d["id"]}, headers=HEADERS)
    assert response.status_code == 202, response.text
    job = codegen.JOBS[response.json()["id"]]
    assert job["framework"] == "costar" and job["approved_rtf"] == COSTAR_SPEC
    monkeypatch.setattr(codegen.harness, "preflight", lambda *args: {"docker": "passed"})
    monkeypatch.setattr(codegen.v04, "acceptance", lambda *args: (None, None))
    # Exercise the normalizer and fail deliberately before actual worker invocation.
    # An approved spec must not call a draft-generation LLM again.
    monkeypatch.setattr(rtf, "normalize_costar", Mock(side_effect=AssertionError("Unexpected LLM call")))
    checked = []
    def capture(original, spec):
        assert isinstance(spec, rtf.COStar)
        text = real_prompt(original, spec)
        assert original == ORIGINAL and "Developers and QA" in text
        checked.append(text)
        return text
    real_prompt = rtf.generation_prompt
    monkeypatch.setattr(rtf, "generation_prompt", capture)
    monkeypatch.setattr(codegen, "run_container", Mock(return_value=1))
    codegen.execute(job, ORIGINAL)
    assert checked and job["rtf"] == COSTAR_SPEC
    assert any("CO-STAR schema validated" in str(e) for e in job["events"])
    rtf.normalize_costar.assert_not_called()


def test_costar_invalid_model_output_returns_json_failure_without_draft(client):
    requirement_review.normalize_costar.side_effect = ValueError("Invalid model output")
    response = client.post(API + "/draft", json={"requirements": ORIGINAL, "framework": "costar"}, headers=HEADERS)
    assert response.status_code == 503
    assert "CO-STAR" in response.json()["detail"]
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0


@pytest.mark.parametrize("framework", ["rtf", "costar"])
@pytest.mark.parametrize("wrapped", [False, True])
def test_real_normalizer_timeout_is_recoverable(client, monkeypatch, framework, wrapped):
    """Both urllib header/read timeouts and wrapped socket timeouts return 504."""
    import urllib.error
    from factory import cost_intelligence

    # Restore real normalization; stub only Ollama's network transport.
    monkeypatch.setattr(requirement_review, "normalize", rtf.normalize)
    monkeypatch.setattr(requirement_review, "normalize_costar", rtf.normalize_costar)
    monkeypatch.setenv("DISHARI_RTF_TIMEOUT", "240")
    error = TimeoutError("timed out")
    if wrapped:
        error = urllib.error.URLError(error)
    opener = Mock(side_effect=error)
    monkeypatch.setattr(rtf.urllib.request, "urlopen", opener)
    recorder = Mock()
    monkeypatch.setattr(cost_intelligence, "record_ollama", recorder)
    cfg = {"requirements": ORIGINAL, "framework": framework, "model": "llama3.2:3b"}
    response = client.post(API + "/draft", json=cfg, headers=HEADERS)
    assert response.status_code == 504, response.text
    detail = response.json()["detail"]
    assert "240 seconds" in detail and "retry" in detail and "No new draft was saved" in detail
    assert opener.call_count == 1  # no automatic replay on a slow local model
    assert opener.call_args.kwargs["timeout"] == 240
    assert recorder.call_args.args[1] == "requirement_" + framework
    assert recorder.call_args.args[-1] == "failed"
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM audit").fetchone()[0] == 0

    # The operator can explicitly retry after recovering the local model.
    answer = COSTAR_SPEC if framework == "costar" else RTF_SPEC
    result = Mock()
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=False)
    result.read.return_value = json.dumps({"response": json.dumps(answer)}).encode()
    opener.side_effect = None
    opener.return_value = result
    retry = client.post(API + "/draft", json=cfg, headers=HEADERS)
    assert retry.status_code == 200, retry.text
    assert retry.json()["spec"] == answer
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 1


@pytest.mark.parametrize("raw,expected", [(None, 180), ("300", 300), ("0", 10),
                                         ("900", 600), ("invalid", 180)])
def test_draft_timeout_matches_execution_settings(monkeypatch, raw, expected):
    from factory.execution_review import settings
    if raw is None:
        monkeypatch.delenv("DISHARI_RTF_TIMEOUT", raising=False)
    else:
        monkeypatch.setenv("DISHARI_RTF_TIMEOUT", raw)
    assert rtf.draft_timeout_seconds() == expected
    assert settings()["rtf_timeout"] == expected


def test_rtf_provider_unavailable_returns_json(client):
    requirement_review.normalize.side_effect = OSError("connection refused")
    response = client.post(API + "/draft", json={"requirements": ORIGINAL}, headers=HEADERS)
    assert response.status_code == 503
    assert "RTF" in response.json()["detail"]
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0


def test_timeout_during_response_read_is_recoverable(client, monkeypatch):
    """A server that sends headers then stalls must not cause an HTTP 500."""
    monkeypatch.setattr(requirement_review, "normalize", rtf.normalize)
    result = Mock()
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=False)
    result.read.side_effect = TimeoutError("timed out while reading")
    opener = Mock(return_value=result)
    monkeypatch.setattr(rtf.urllib.request, "urlopen", opener)
    reply = client.post(API + "/draft", json={"requirements": ORIGINAL}, headers=HEADERS)
    assert reply.status_code == 504
    assert opener.call_count == 1
    assert result.read.call_count == 1
    with requirement_review.db() as db:
        assert db.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0
