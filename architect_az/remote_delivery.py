import os,re,subprocess,tempfile,shutil
from pathlib import Path
def deliver(workspace,run_id):
    if os.getenv("STUDIO_ENABLE_REMOTE_DELIVERY")!="1": raise RuntimeError("Remote delivery disabled")
    repo=os.environ["STUDIO_DELIVERY_REPO"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo): raise ValueError("Invalid repository")
    if not re.fullmatch(r"[a-f0-9-]{36}",run_id): raise ValueError("Invalid run")
    branch="studio/"+run_id
    base=os.getenv("STUDIO_DELIVERY_BASE","main")
    def run(cwd,*args):
        p=subprocess.run(args,cwd=cwd,capture_output=True,text=True,timeout=120)
        if p.returncode: raise RuntimeError("Delivery command failed: "+args[0])
        return p.stdout.strip()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/"repo"
        run(tmp,"git","clone","--branch",base,"--single-branch","https://github.com/"+repo+".git",str(root))
        run(root,"git","checkout","-b",branch)
        target=root/"studio-deliveries"/run_id
        if target.exists(): raise ValueError("Delivery already exists")
        target.mkdir(parents=True)
        # Export committed content only, not untracked local secrets.
        archive=Path(tmp)/"artifact.zip"
        run(workspace,"git","archive","--format=zip","-o",str(archive),"HEAD")
        shutil.unpack_archive(str(archive),target)
        run(root,"git","add","--","studio-deliveries/"+run_id)
        run(root,"git","-c","user.name=Dishari Nova","-c","user.email=studio@localhost","commit","-m","Approved studio delivery "+run_id)
        run(root,"git","push","origin","HEAD:refs/heads/"+branch)
        url=run(root,"gh","pr","create","--repo",repo,"--head",branch,"--base",base,"--title","Studio delivery "+run_id,"--body","Human-approved reference artifact. Review before merging.")
    return {"branch":branch,"pull_request":url}
