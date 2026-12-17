import pytest
from factory import governed_git as git
from governed_git_fixture import FakeGitHub

CFG={"mode":"local","repository":"calculator-four-ops-demo","base_branch":"main"}
CASE="a"*32
FILES={"calc.py":"def add(a,b): return a+b\n","test_calc.py":"import unittest\n"}

@pytest.fixture
def remote(monkeypatch):
    h=FakeGitHub()
    monkeypatch.setenv("DISHARI_GOVERNED_PR","1")
    monkeypatch.setenv("DISHARI_GITHUB_OWNER","example")
    monkeypatch.setenv("DISHARI_GOVERNED_PR_REPOS",h.repository)
    monkeypatch.setattr(git,"api",h.api)
    return h

def test_capture_requires_opt_in_allowlist_and_private(remote,monkeypatch):
    monkeypatch.setenv("DISHARI_GOVERNED_PR","0")
    with pytest.raises(git.PublicationError,match="Enable"): git.capture_target(CFG)
    monkeypatch.setenv("DISHARI_GOVERNED_PR","1")
    monkeypatch.setenv("DISHARI_GOVERNED_PR_REPOS","")
    with pytest.raises(git.PublicationError,match="not in"): git.capture_target(CFG)
    monkeypatch.setenv("DISHARI_GOVERNED_PR_REPOS",remote.repository)
    remote.private=False
    with pytest.raises(git.PublicationError,match="private"): git.capture_target(CFG)
    assert not remote.write_calls()

def test_publish_and_retry_reconciles_exact_revision(remote):
    target=git.capture_target(CFG)
    result=git.publish(target,CASE,0,"digest",FILES)
    assert result["branch"]=="factory/"+CASE+"-r0"
    assert result["url"]=="https://github.com/"+remote.repository+"/pull/1"
    assert remote.refs["main"]==remote.base
    assert remote.trees[result["tree"]]["calc.py"]==("100644",git.blob_sha(FILES["calc.py"]))
    assert "README.md" in remote.trees[result["tree"]]
    assert [p for p,d in remote.write_calls()]==["/git/trees","/git/commits","/git/refs","/pulls"]
    assert git.publish(target,CASE,0,"digest",FILES)==result
    assert len(remote.write_calls())==4 and len(remote.prs)==1
    new=git.publish(target,CASE,1,"new-digest",{**FILES,"calc.py":"x=1"})
    assert new["branch"]!=result["branch"] and new["number"]==2
    assert remote.prs[0]["draft"] and remote.refs["main"]==remote.base

def test_partial_failure_and_response_loss(remote):
    target=git.capture_target(CFG)
    remote.fail_pr_once=True
    with pytest.raises(git.PublicationError,match="Fixture"): git.publish(target,CASE,0,"digest",FILES)
    assert len(remote.refs)==2 and not remote.prs
    remote.fail_pr_after_create=True
    result=git.publish(target,CASE,0,"digest",FILES)
    assert result["number"]==1 and len(remote.refs)==2 and len(remote.prs)==1
    assert sum(p=="/git/refs" for p,d in remote.write_calls())==1
    assert git.publish(target,CASE,0,"digest",FILES)["number"]==1

def test_remote_drift_and_collision_block_review(remote):
    target=git.capture_target(CFG)
    result=git.publish(target,CASE,0,"digest",FILES)
    before=len(remote.write_calls())
    with pytest.raises(git.PublicationError,match="different content"):
        git.publish(target,CASE,0,"changed",{**FILES,"calc.py":"x=2"})
    remote.prs[0]["draft"]=False
    with pytest.raises(git.PublicationError,match="open draft"): git.verify_publication(target,result)
    remote.prs[0]["draft"]=True
    remote.refs[result["branch"]]="b"*40
    with pytest.raises(git.PublicationError,match="branch changed"): git.verify_publication(target,result)
    remote.refs["main"]="c"*40
    with pytest.raises(git.PublicationError,match="Base branch advanced"): git.publish(target,CASE,1,"digest",FILES)
    assert len(remote.write_calls())==before

def test_existing_repo_preserves_hidden_entries_and_baseline_tests(remote,monkeypatch):
    h=FakeGitHub({"README.md":"# Existing","app.py":"x=0","test_app.py":"import unittest",".github/workflows/ci.yml":"name: ci"})
    monkeypatch.setattr(git,"api",h.api)
    with pytest.raises(git.PublicationError,match="README-only"): git.capture_target(CFG)
    target=git.capture_target({**CFG,"mode":"existing"})
    with pytest.raises(git.PublicationError,match="deletion"): git.publish(target,CASE,0,"digest",FILES)
    with pytest.raises(git.PublicationError,match="baseline tests"):
        git.publish(target,CASE,0,"digest",{"README.md":"# Existing","app.py":"x=1","test_app.py":"oops"})
    result=git.publish(target,CASE,0,"digest",{"README.md":"# Existing","app.py":"x=1","test_app.py":"import unittest"})
    assert h.trees[result["tree"]][".github/workflows/ci.yml"]==("100644",git.blob_sha("name: ci"))
    assert h.trees[result["tree"]]["app.py"][1]==git.blob_sha("x=1")
    assert h.refs["main"]==h.base
