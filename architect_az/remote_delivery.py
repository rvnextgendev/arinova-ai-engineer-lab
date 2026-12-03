import os,re,subprocess
from urllib.parse import urlparse

def deliver(workspace,run_id):
    if os.getenv("STUDIO_ENABLE_REMOTE_DELIVERY")!="1":
        raise RuntimeError("Remote delivery disabled")
    repo=os.environ["STUDIO_DELIVERY_REPO"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo): raise ValueError("Invalid repository")
    branch="studio/"+run_id
    def run(*args):
        p=subprocess.run(args,cwd=workspace,capture_output=True,text=True,timeout=120)
        if p.returncode: raise RuntimeError("Delivery command failed: "+args[0])
        return p.stdout.strip()
    # Dedicated delivery repository must already contain a compatible base history.
    run("git","push","https://github.com/"+repo+".git","HEAD:refs/heads/"+branch)
    url=run("gh","pr","create","--repo",repo,"--head",branch,"--base",os.getenv("STUDIO_DELIVERY_BASE","main"),"--title","Studio delivery "+run_id,"--body","Human-approved reference artifact. Review before merging.")
    return {"branch":branch,"pull_request":url}
