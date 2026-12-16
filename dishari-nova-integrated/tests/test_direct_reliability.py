"""Run the trusted Direct script against deterministic streamed provider fixtures."""
import io
import json
import sys
import urllib.request
import urllib.error
import pytest
from factory.engines import DIRECT, DIRECT_PROFILES

FILES = [
    {"path":"calculator.py","content":"def add(a,b):\n    return a+b\n"},
    {"path":"test_calculator.py","content":"import unittest\nfrom calculator import add\nclass Test(unittest.TestCase):\n    def test_add(self): self.assertEqual(add(2,3),5)\n"},
    {"path":"README.md","content":"Run python -m unittest discover -v.\n"},
]


def stream(files=None,reason="stop",done=True,raw=None):
    content=json.dumps({"files": files}) if raw is None else raw
    rows=[{"message":{"content":content[:20]},"done":False},
          {"message":{"content":content[20:]},"done":False}]
    if done:
        rows.append({"message":{"content":""},"done":True,"done_reason":reason,
                     "prompt_eval_count":123,"eval_count":321})
    return io.BytesIO(("\n".join(json.dumps(x) for x in rows)+"\n").encode())


def run(tmp_path,monkeypatch,responses,requests,profile="balanced",prompt="Create a Python calculator"):
    settings={**DIRECT_PROFILES[profile],"timeout":900}
    monkeypatch.setattr(sys,"argv",["worker","test",prompt,"nonce",json.dumps(settings)])
    responses=iter(responses)
    def urlopen(req,timeout):
        requests.append((json.loads(req.data),timeout))
        value=next(responses)
        if isinstance(value,Exception):
            raise value
        return value
    monkeypatch.setattr(urllib.request,"urlopen",urlopen)
    exec(compile(DIRECT.replace("'/workspace'",repr(str(tmp_path))),"<direct>","exec"),{})


def test_truncation_retries_with_larger_budget_and_no_partial_files(tmp_path,monkeypatch,capsys):
    requests=[]
    run(tmp_path,monkeypatch,[stream(FILES,reason="length"),stream(FILES)],requests)
    assert [x[0]["options"]["num_predict"] for x in requests]==[4096,6144]
    assert all(x[0]["stream"] is True and x[1]>240 for x in requests)
    assert sorted(p.name for p in tmp_path.iterdir())==["README.md","calculator.py","test_calculator.py"]
    log=capsys.readouterr().out
    assert '"status": "output_truncated"' in log and '"status": "validated_output"' in log
    assert '"ok": false' in log and '"ok": true' in log


@pytest.mark.parametrize("bad,expected",[
    (lambda:stream(FILES,reason="length"),"output_truncated"),
    (lambda:stream(FILES,done=False),"incomplete_stream"),
    (lambda:stream(FILES[:1]),"incomplete_project"),
    (lambda:stream([{"path":"calculator.py","content":"def broken("},*FILES[1:]]),"invalid_python_syntax"),
])
def test_incomplete_generation_fails_closed(tmp_path,monkeypatch,capsys,bad,expected):
    requests=[]
    with pytest.raises(RuntimeError,match=expected):
        run(tmp_path,monkeypatch,[bad(),bad()],requests)
    assert list(tmp_path.iterdir())==[]
    assert len(requests)==2


def test_oversized_approved_prompt_fails_before_call(tmp_path,monkeypatch,capsys):
    requests=[]
    with pytest.raises(RuntimeError,match="context budget"):
        run(tmp_path,monkeypatch,[],requests,profile="compact",prompt="x"*12000)
    assert not requests
    assert "context_budget_exceeded" in capsys.readouterr().out


def test_provider_memory_failure_not_retried_blindly(tmp_path,monkeypatch,capsys):
    requests=[]
    error=urllib.error.HTTPError("http://local",500,"error",{},io.BytesIO(b'{"error":"model requires more system memory"}'))
    with pytest.raises(RuntimeError,match="provider_memory"):
        run(tmp_path,monkeypatch,[error],requests)
    assert len(requests)==1 and not list(tmp_path.iterdir())
    assert "provider_memory" in capsys.readouterr().out


def test_omitted_source_cannot_be_overwritten(tmp_path,monkeypatch,capsys):
    (tmp_path/"large.py").write_text("# existing\n"+"# preserve me\n"*3000)
    requests=[]
    with pytest.raises(RuntimeError,match="unsafe_output_path"):
        run(tmp_path,monkeypatch,[stream([*FILES,{"path":"large.py","content":"x=1\n"}])],requests,profile="compact")
    assert (tmp_path/"large.py").read_text().startswith("# existing\n")
    assert not (tmp_path/"calculator.py").exists()


def test_explicit_independent_calculator_contract_rejects_incomplete_project(tmp_path,monkeypatch):
    from factory.v04_harness import acceptance
    import subprocess
    monkeypatch.delenv("DISHARI_ACCEPTANCE_DIR",raising=False)
    assert acceptance("other-demo","Acceptance contract: calculator-four-ops")[0] is None
    script,contract=acceptance("calculator-four-ops-demo","Acceptance contract: calculator-four-ops")
    assert script and "divide" in contract
    (tmp_path/"calculator.py").write_text("def add(a,b): return a+b")
    result=subprocess.run([sys.executable,"-c",script.replace("'/workspace'",repr(str(tmp_path)))],cwd=tmp_path,capture_output=True,text=True)
    assert result.returncode!=0
