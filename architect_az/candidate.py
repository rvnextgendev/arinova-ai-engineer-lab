import hashlib, tempfile, subprocess, shutil
from pathlib import Path

def promote(workspace,job,expected):
    from factory import policy_delivery as pd
    w,_,_=pd.load(job)
    current=pd.snapshot(w)
    if pd.digest(current)!=expected: raise ValueError("Candidate changed")
    source=current.get("business.py")
    if not source: raise ValueError("Missing candidate")
    # Run only in an explicitly provisioned Docker sandbox; never execute candidate on host.
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        (p/"business.py").write_text(source,encoding="utf-8")
        shutil.copy2(workspace/"test_business.py",p/"test_business.py")
        result=subprocess.run(["docker","run","--rm","--network","none","--read-only","--cap-drop","ALL","--security-opt","no-new-privileges","--memory","512m","--pids-limit","64","--tmpfs","/tmp","--mount",f"type=bind,source={p.resolve()},target=/work,readonly","-w","/work","arinova-openhands-worker","python","-m","pytest","-q","-p","no:cacheprovider"],capture_output=True,text=True,timeout=120)
        if result.returncode: raise ValueError("Candidate sandbox tests failed")
    pd.approve(job,expected)
    # Keep candidate separate from executable host baseline.
    target=workspace/"approved-candidate.txt"
    target.write_text(source,encoding="utf-8")
    return {"digest":expected,"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"sandbox_tests":"passed","artifact":target.name}
