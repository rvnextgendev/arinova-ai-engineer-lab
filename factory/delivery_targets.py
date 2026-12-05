"""Project-authorized delivery destination registry; no remote writes."""
import re
from contextlib import closing

def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS delivery_targets(
      project TEXT PRIMARY KEY, tenant TEXT NOT NULL, mode TEXT NOT NULL,
      provider TEXT NOT NULL, repository TEXT NOT NULL, branch TEXT NOT NULL,
      policy TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1)""")

def read(reg, project):
    with closing(reg.connect()) as c,c:
        init(c)
        row=c.execute("SELECT * FROM delivery_targets WHERE project=?",(project,)).fetchone()
        return dict(row) if row else None

def save(reg, project, tenant, mode, provider, repository, branch, policy):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}",tenant): raise ValueError("Invalid tenant ID")
    if mode not in ("internal","customer"): raise ValueError("Invalid mode")
    if (mode=="internal") != (tenant=="internal"): raise ValueError("Internal mode requires internal tenant")
    if provider not in ("github","azure-devops","gitlab","bitbucket"): raise ValueError("Invalid provider")
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+){1,4}",repository) or any(x in (".","..") for x in repository.split("/")): raise ValueError("Use repository path, not URL or credentials")
    if not re.fullmatch(r"(feature|fix|bugfix|users)/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*",branch): raise ValueError("Only explicitly named working branches are supported")
    if policy not in ("pull-request","artifact-only"): raise ValueError("Invalid delivery policy")
    with closing(reg.connect()) as c,c:
        init(c)
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT tenant,mode FROM delivery_targets WHERE project=?",(project,)).fetchone()
        if old and (old["tenant"],old["mode"])!=(tenant,mode): raise ValueError("Tenant binding is immutable; create a new project")
        c.execute("""INSERT INTO delivery_targets VALUES(?,?,?,?,?,?,?,1)
          ON CONFLICT(project) DO UPDATE SET provider=excluded.provider,repository=excluded.repository,
          branch=excluded.branch,policy=excluded.policy,revision=delivery_targets.revision+1""",
          (project,tenant,mode,provider,repository,branch,policy))
        reg.event(c,project,"delivery-config","Delivery destination configured; no remote operation")
    return read(reg,project)

def preview(reg, project, question):
    from engineering_memory import build
    target=read(reg,project)
    if not target: raise ValueError("Configure delivery destination first")
    p=reg.get(project)
    return {"destination":target,"project_stage":p["stage"],
            "context":build(reg,project,question),
            "remote_write_enabled":False,
            "next_steps":["Checkout authorized repository (pending adapter)","Develop and test","Review exact diff and destination","Approve and deliver (pending adapter)"]}
