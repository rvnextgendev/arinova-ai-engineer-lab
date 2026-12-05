"""Project-scoped local pilot memory. Only explicitly approved notes enter context."""
import re, json, hashlib
from contextlib import closing

def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS engineering_memory(
        project TEXT NOT NULL, key TEXT NOT NULL, kind TEXT NOT NULL,
        content TEXT NOT NULL, author TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(project,key))""")

def list_memory(reg, project):
    with closing(reg.connect()) as c,c:
        init(c)
        return [dict(r) for r in c.execute("SELECT key,kind,content,author,approved FROM engineering_memory WHERE project=? ORDER BY key",(project,))]

def write(reg, project, kind, content, author):
    if kind not in ("semantic","episodic","procedural","project"): raise ValueError("Invalid memory kind")
    content=content.strip()
    if not 1<=len(content)<=4000: raise ValueError("Memory must contain 1–4000 characters")
    if re.search(r"(?i)(password|api[_ -]?key|secret|bearer)\s*[:=]|-----BEGIN .*PRIVATE KEY",content): raise ValueError("Potential secret")
    key=hashlib.sha256((kind+"\0"+content).encode()).hexdigest()
    with closing(reg.connect()) as c,c:
        init(c)
        c.execute("INSERT OR IGNORE INTO engineering_memory VALUES(?,?,?,?,?,0)",(project,key,kind,content,author))
    return key

def change(reg,project,key,action):
    with closing(reg.connect()) as c,c:
        init(c)
        if action=="approve": r=c.execute("UPDATE engineering_memory SET approved=1 WHERE project=? AND key=?",(project,key))
        elif action=="delete": r=c.execute("DELETE FROM engineering_memory WHERE project=? AND key=?",(project,key))
        else: raise ValueError("Invalid action")
        if r.rowcount!=1: raise ValueError("Memory not found")

def build(reg,project,question,budget=4000):
    if not 256<=budget<=16000: raise ValueError("Character budget must be 256–16000")
    words=set(re.findall(r"\w+",question.lower()))
    ranked=[]
    for m in list_memory(reg,project):
        if not m["approved"]: continue
        score=len(words & set(re.findall(r"\w+",m["content"].lower())))
        if score: ranked.append((score,m))
    ranked.sort(key=lambda x:(-x[0],x[1]["key"]))
    selected=[]; used=2
    for score,m in ranked:
        item={"key":m["key"],"kind":m["kind"],"content":m["content"],"score":score}
        candidate=json.dumps(selected+[item],ensure_ascii=False)
        if len(candidate)<=budget: selected.append(item);used=len(candidate)
    return {"memories":selected,"characters":used,"budget":budget,"matched":len(ranked),"excluded":len(ranked)-len(selected),"method":"keyword overlap; whole-record budget filtering"}
