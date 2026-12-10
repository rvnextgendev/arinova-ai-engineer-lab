"""Opt-in learning pilot. Static validation only; no production publication."""
import sqlite3, json, difflib
from contextlib import closing, contextmanager
from factory.skill_intelligence import export_skill
RULES = {
 "timeout": ("python-development", "Verify output before retrying and enforce bounded deadlines."),
 "regression": ("regression-testing", "Reproduce failures and compare unaffected behavior against baseline."),
 "dependency": ("repository-analysis", "Inspect transitive dependencies before editing."),
 "citation": ("rag-development", "Reject unsupported claims and verify citations against evidence."),
 "secret": ("security-review", "Scan artifacts for credentials before delivery."),
 "sql": ("sql-development", "Compare unaffected SQL behavior against baseline and test null dates."),
}
class Store:
    def __init__(self, path): self.path = path
    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.path)) as c:
            c.row_factory = sqlite3.Row
            with c:
                c.execute("CREATE TABLE IF NOT EXISTS candidates(id INTEGER PRIMARY KEY, skill TEXT, base TEXT, body TEXT, parent INTEGER, state TEXT, reviewer TEXT)")
                c.execute("CREATE TABLE IF NOT EXISTS active(skill TEXT PRIMARY KEY, version INTEGER)")
                c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, kind TEXT, version INTEGER, at TEXT DEFAULT CURRENT_TIMESTAMP)")
                c.execute("BEGIN IMMEDIATE")
                yield c
    def row(self,c,v):
        r=c.execute("SELECT * FROM candidates WHERE id=?",(v,)).fetchone()
        if not r: raise ValueError("Unknown candidate")
        return r
    def current(self,c,skill):
        a=c.execute("SELECT version FROM active WHERE skill=?",(skill,)).fetchone()
        return a[0] if a else None
    def event(self,c,kind,v):
        c.execute("INSERT INTO events(kind,version) VALUES (?,?)",(kind,v))
    def propose(self,category):
        if category not in RULES: raise ValueError("Unknown failure category")
        skill,lesson=RULES[category]
        with self.tx() as c:
            parent=self.current(c,skill)
            base=self.row(c,parent)["body"] if parent else export_skill(skill)
            if lesson in base: raise ValueError("Lesson already present")
            body=base.rstrip()+"\n\n- "+lesson+"\n"
            v=c.execute("INSERT INTO candidates(skill,base,body,parent,state) VALUES (?,?,?,?,?)",(skill,base,body,parent,"draft")).lastrowid
            self.event(c,"candidate-created",v)
            return v
    def compare(self,v):
        with self.tx() as c:
            r=self.row(c,v)
            return "".join(difflib.unified_diff(r["base"].splitlines(True),r["body"].splitlines(True),fromfile="baseline",tofile="candidate"))
    def validate(self,v):
        with self.tx() as c:
            r=self.row(c,v)
            if r["state"]!="draft": raise ValueError("Not a draft")
            ok=any(r["skill"]==skill and r["body"]==r["base"].rstrip()+"\n\n- "+lesson+"\n" for skill,lesson in RULES.values()) and r["body"].startswith("---\n") and len(r["body"])<50000
            c.execute("UPDATE candidates SET state=? WHERE id=?",("static-validated" if ok else "rejected",v))
            self.event(c,"static-validation-passed" if ok else "validation-failed",v)
            return ok
    def publish(self,v,reviewer):
        if not reviewer.strip(): raise ValueError("Reviewer required")
        with self.tx() as c:
            r=self.row(c,v)
            if r["state"]!="static-validated": raise ValueError("Static validation required")
            if self.current(c,r["skill"])!=r["parent"]: raise ValueError("Stale candidate")
            c.execute("UPDATE candidates SET state='pilot-published',reviewer=? WHERE id=?",(reviewer,v))
            c.execute("INSERT OR REPLACE INTO active VALUES (?,?)",(r["skill"],v))
            self.event(c,"pilot-published",v)
    def rollback(self,skill):
        with self.tx() as c:
            v=self.current(c,skill)
            if not v: raise ValueError("No active override")
            parent=self.row(c,v)["parent"]
            c.execute("DELETE FROM active WHERE skill=?",(skill,))
            if parent: c.execute("INSERT INTO active VALUES (?,?)",(skill,parent))
            self.event(c,"rollback",v)
    def resolve_for_job(self,skill):
        """Apply only approved append-only lessons to the current trusted baseline."""
        with self.tx() as c:
            v=self.current(c,skill)
            baseline=export_skill(skill)
            lessons=[]
            seen=set()
            while v:
                if v in seen: raise ValueError("Invalid learning chain")
                seen.add(v)
                r=self.row(c,v)
                if r["skill"]!=skill or r["state"]!="pilot-published":
                    raise ValueError("Unapproved learning version")
                matches=[lesson for name,lesson in RULES.values() if name==skill and r["body"]==r["base"].rstrip()+"\n\n- "+lesson+"\n"]
                if len(matches)!=1: raise ValueError("Invalid learned lesson")
                lessons.append(matches[0])
                v=r["parent"]
            return baseline.rstrip()+"".join("\n\n- "+lesson for lesson in reversed(lessons) if lesson not in baseline)+"\n", self.current(c,skill)
    def resolve(self,skill):
        with self.tx() as c:
            v=self.current(c,skill)
            return self.row(c,v)["body"] if v else export_skill(skill)
    def snapshot(self):
        with self.tx() as c:
            return {"versions":[dict(r) for r in c.execute("SELECT id,skill,parent,state,reviewer FROM candidates ORDER BY id DESC LIMIT 100")],"active":[dict(r) for r in c.execute("SELECT * FROM active")],"events":[dict(r) for r in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 100")]}
