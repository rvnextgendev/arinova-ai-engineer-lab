import hashlib,json,shutil
from pathlib import Path

def package(root,workspace,project):
    target=workspace/"reference"
    target.mkdir(exist_ok=True)
    if project=="nonai":
        for name in ("employee","employee-ui"):
            shutil.copytree(root/"examples"/name,target/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns("node_modules","dist","bin","obj",".git","__pycache__"))
    else:
        for name in ("hr_reference.py","integrations.py"):
            shutil.copy2(root/name,target/name)
        (target/"README.md").write_text("HR adapter requires Architect Studio and factory.policy_hybrid from the parent repository. Configure ARINOVA_POLICY_DSN and Ollama. This is not a standalone application.")
    manifest={p.relative_to(workspace).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(target.rglob("*")) if p.is_file() and p.name!="manifest.json"}
    (target/"manifest.json").write_text(json.dumps(manifest,indent=2))
    return {"files":len(manifest),"manifest":"reference/manifest.json","verification":"reference application CI is separate from local baseline tests"}

def verify(workspace):
    manifest=json.loads((workspace/"reference/manifest.json").read_text())
    for name,digest in manifest.items():
        if hashlib.sha256((workspace/name).read_bytes()).hexdigest()!=digest:
            raise ValueError("Reference artifact changed: "+name)
    return len(manifest)
