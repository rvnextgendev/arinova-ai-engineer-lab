import json
import pytest
from fastapi import HTTPException
from factory import requirement_review as review
from factory.codegen import Requirement
from factory.checkpoints import save, handoff

def test_approval_single_use_and_binding(tmp_path, monkeypatch):
    monkeypatch.setenv("DISHARI_APPROVAL_DB", str(tmp_path/"approval.db"))
    req = Requirement(requirements="Create calculator", normalize_rtf=True, approval_id="test")
    spec = {"role":"Developer","task":"Create calculator","format":["Python"],"clarifications":[]}
    with review.db() as c:
        c.execute("INSERT INTO drafts VALUES (?,?,?,?,?)", ("test",review.canonical(req),json.dumps(spec),1,"pending"))
    with pytest.raises(HTTPException):
        review.consume(req)
    with review.db() as c:
        c.execute("UPDATE drafts SET state='approved'")
    with pytest.raises(HTTPException):
        review.consume(req.model_copy(update={"requirements":"Different requirement"}))
    assert review.consume(req)==spec
    with pytest.raises(HTTPException):
        review.consume(req)

def test_checkpoint_partial_and_validated(tmp_path):
    root=tmp_path/"workspace"
    root.mkdir()
    (root/"calculator.py").write_text("def add(a,b): return a+b")
    (root/".env").write_text("secret")
    job={"id":"a"*32,"engine":"direct","engine_attempts":1}
    record=save(root,job,"generation_failed")
    assert not record["validated"]
    assert list(record["files"])==["calculator.py"]
    assert "calculator.py" in handoff(record)
    snapshot=tmp_path/"checkpoints"/job["id"]/record["id"]/"files"/"calculator.py"
    assert snapshot.read_text()==(root/"calculator.py").read_text()
    assert save(root,job,"evaluation_passed")["validated"]
