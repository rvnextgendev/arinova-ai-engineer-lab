"""Local A-Z foundation. Run: python -m uvicorn architect_az.app:app --port 8795"""
import os, json, sqlite3, uuid, pathlib, subprocess, sys, time, secrets
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.responses import HTMLResponse, Response
from architect_az import metrics, access, recovery
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from langgraph.graph import StateGraph, START, END
from typing import TypedDict
from architect_az import integrations
from architect_az.telemetry import tracer
from opentelemetry.trace import Status, StatusCode
from threading import RLock
LOCK=RLock()
ROOT=pathlib.Path(__file__).resolve().parent
DATA=ROOT/'local-data'
DATA.mkdir(exist_ok=True)
app=FastAPI(title="Dishari Nova Architect Studio")
@app.middleware("http")
async def enterprise(request,call_next):
    if os.getenv("STUDIO_AUTH_MODE")!="oidc" or request.url.path=="/": return await call_next(request)
    try: p=access.authenticate(request.headers.get("authorization",""))
    except Exception: return JSONResponse({"detail":"Authentication required"},401)
    if not access.permit(p,request.method,request.url.path): return JSONResponse({"detail":"Access denied"},403)
    token=access.principal.set(p)
    try: return await call_next(request)
    finally: access.principal.reset(token)
def db():
    from architect_az.storage import connect
    return connect(DATA/'studio.db')
def auth(authorization: str=Header(default="")):
    if os.getenv("STUDIO_AUTH_MODE")=="oidc":
        if access.principal.get() is None: raise HTTPException(401)
        return
    token=os.environ.get("STUDIO_TOKEN")
    if not token or not secrets.compare_digest(authorization,"Bearer "+token):
        raise HTTPException(401,"Configure STUDIO_TOKEN and provide bearer token")
class Request(BaseModel):
    live: bool = False
    coding: bool = False
    project: str
    requirement: str
class State(TypedDict):
    owner:str
    live:bool
    coding:bool
    id:str
    project:str
    requirement:str
    step:int
    events:list
    status:str
    evidence:dict
STAGES=["Requirements","Memory","Architecture ADR","Architecture approval","Planning","Generate","Test","Evaluation","Security","Delivery approval","Git commit","Learning"]
def load(id):
    with db() as c:
        r=c.execute("SELECT state FROM runs WHERE id=?",(id,)).fetchone()
    if not r: raise HTTPException(404)
    state=json.loads(r['state']); access.check(state); return state
def save(s):
    with db() as c:
        c.execute("INSERT OR REPLACE INTO runs VALUES (?,?)",(s["id"],json.dumps(s)))
def remember(s,kind,content):
    with db() as c:
        c.execute("INSERT INTO memory(project,kind,content) VALUES (?,?,?)",(s.get("owner","local")+":"+s["project"],kind,json.dumps(content)))
def command(args,cwd):
    p=subprocess.run(args,cwd=cwd,capture_output=True,text=True,timeout=60)
    if p.returncode: raise RuntimeError((p.stdout+p.stderr)[-3000:])
    return (p.stdout+p.stderr)[-3000:]
def workspace(s):
    return DATA/s["id"]
def execute(s):
    i=s["step"]; name=STAGES[i]; w=workspace(s); e=s["evidence"]; start=time.monotonic()
    try:
        if i==0:
            e[name]={"requirement":s["requirement"],"scope":"fixed reference template; arbitrary requirements require review"}
        elif i==1:
            with db() as c:
                e[name]=[dict(r) for r in c.execute("SELECT kind,content FROM memory WHERE project=? ORDER BY id DESC LIMIT 10",(s.get("owner","local")+":"+s["project"],))]
        elif i==2:
            adr={"decision":"Python local reference application","reason":"portable baseline","alternative":".NET/Angular or FastAPI RAG production implementation"}
            remember(s,"ADR",adr); e[name]=adr
        elif i in (3,9):
            return {"status":"awaiting_approval"}
        elif i==4:
            e[name]={"agents":["planner","developer","tester","reviewer"],"dependencies":["generate","test","evaluate","security","deliver"]}
            if s.get("live"):
                import asyncio
                e["MCP"]=asyncio.run(integrations.mcp_inventory())
                from architect_az.coordination import run
                e["Architect plan"]=run(s["requirement"],e.get("Memory",[]))
        elif i==5:
            w.mkdir(exist_ok=True)
            if s["project"]=="ai":
                source='def answer(question, policy):\n    words=set(question.lower().split())\n    lines=policy.splitlines()\n    ranked=sorted(enumerate(lines,1),key=lambda x:len(words & set(x[1].lower().split())),reverse=True)\n    if not ranked or not words & set(ranked[0][1].lower().split()): return {"answer":"Not found","citation":None}\n    return {"answer":ranked[0][1],"citation":ranked[0][0]}\n'
                test='from business import answer\ndef test_answer():\n    assert answer("leave","Annual leave is 20 days")["citation"]==1\n    assert answer("unknown","Annual leave")["citation"] is None\n'
            else:
                source='def request_leave(days,balance):\n    if type(days) is not int or days<=0 or days>balance: raise ValueError("Invalid leave")\n    return {"status":"pending","remaining":balance-days}\n'
                test='from business import request_leave\nimport pytest\ndef test_leave():\n    assert request_leave(2,5)["remaining"]==3\n    with pytest.raises(ValueError): request_leave(6,5)\n'
            (w/'business.py').write_text(source); (w/'test_business.py').write_text(test)
            (w/'README.md').write_text("# Reference application\n"+s["requirement"])
            e[name]=["business.py","test_business.py","README.md"]
            from architect_az.reference_delivery import package
            e["Reference package"]=package(ROOT,w,s["project"])
            if s.get("coding"):
                e["OpenHands review"]=integrations.openhands(w,s["requirement"])
                e["OpenHands review"]["applied"]=False
        elif i==6:
            e[name]=command([sys.executable,"-m","pytest","-q","-p","no:cacheprovider"],w)
        elif i==7:
            e[name]={"method":"deterministic test gate","passed":bool(e.get("Test")),"llm_judge":"disabled"}
            if s.get("live"):
                from architect_az.evaluation import evaluate
                e[name]["llm_judge"]=evaluate(s["requirement"],e)
                if s.get("coding") and e[name]["llm_judge"]["needs_revision"]:
                    e["OpenHands review"]=integrations.openhands(w,s["requirement"]+"\nReview feedback: "+json.dumps(e[name]["llm_judge"]["assessment"]))
                    e["OpenHands review"]["applied"]=False
                    e[name]["correction"]="Revised candidate generated; sandbox test and human approval required"
        elif i==8:
            import ast
            tree=ast.parse((w/'business.py').read_text())
            assert not any(isinstance(n,(ast.Import,ast.ImportFrom)) for n in ast.walk(tree))
            e[name]={"static_template_check":"passed","production_security":"not validated"}
        elif i==10:
            if not (w/'.git').exists(): command(["git","init"],w)
            from architect_az.reference_delivery import verify
            verify(w)
            command(["git","add","business.py","test_business.py","README.md","reference"],w)
            if e.get("Approved candidate"): command(["git","add","approved-candidate.txt"],w)
            if command(["git","status","--porcelain","--untracked-files=no"],w).strip():
                command(["git","-c","user.name=Dishari Nova","-c","user.email=studio@localhost","commit","-m","Generate reference application"],w)
            e[name]={"commit":command(["git","rev-parse","HEAD"],w).strip(),"remote_push":"not configured"}
        elif i==11:
            remember(s,"lesson",{"tests":e["Test"],"commit":e["Git commit"]})
            e[name]="Validated test and commit evidence stored"
        return {"step":i+1,"status":"complete" if i+1==len(STAGES) else "ready","evidence":e,"events":s["events"]+[{"stage":name,"status":"passed","seconds":round(time.monotonic()-start,3)}]}
    except Exception as ex:
        return {"status":"failed","events":s["events"]+[{"stage":name,"status":"failed","error":str(ex)}]}
g=StateGraph(State); g.add_node("execute",execute); g.add_edge(START,"execute"); g.add_edge("execute",END); graph=g.compile()
@app.post("/runs",dependencies=[Depends(auth)])
def create(r:Request):
    if r.project not in ("ai","nonai") or not r.requirement.strip() or len(r.requirement)>5000: raise HTTPException(400)
    s={"owner":access.scope(),"live":r.live,"coding":r.coding,"id":str(uuid.uuid4()),"project":r.project,"requirement":r.requirement,"step":0,"events":[],"status":"ready","evidence":{}}
    save(s); return s
@app.get("/runs/{id}",dependencies=[Depends(auth)])
def get(id:str): return load(id)
@app.post("/runs/{id}/advance",dependencies=[Depends(auth)])
def advance(id:str):
    with LOCK, recovery.lock(id):
        s=load(id)
        if s["status"] not in ("ready","failed"): raise HTTPException(409)
        if sum(x.get("status")=="failed" and x.get("stage")==STAGES[s["step"]] for x in s["events"][max([i+1 for i,x in enumerate(s["events"]) if x.get("status")=="replayed"],default=0):])>=3:
            s["status"]="dead_letter"; save(s); return s
        with tracer.start_as_current_span("architect.stage") as span:
            span.set_attribute("workflow.id",id)
            span.set_attribute("workflow.stage",STAGES[s["step"]])
            from architect_az.checkpoints import invoke
            started=time.monotonic()
            stage=STAGES[s["step"]]
            s=invoke(g,graph,s)
            metrics.record(stage,s["status"],time.monotonic()-started)
            span.set_attribute("workflow.status",s["status"])
            if s["status"]=="failed": span.set_status(Status(StatusCode.ERROR))
            save(s)
        return s
@app.post("/runs/{id}/approve",dependencies=[Depends(auth)])
def approve(id:str):
    with LOCK, recovery.lock(id):
        s=load(id)
        if s["status"]!="awaiting_approval": raise HTTPException(409)
        s["events"].append({"stage":STAGES[s["step"]],"status":"human approved"})
        s["step"]+=1; s["status"]="ready"; save(s); return s
@app.post("/runs/{id}/replay",dependencies=[Depends(auth)])
def replay(id:str):
    with LOCK, recovery.lock(id):
        s=load(id)
        if s["status"]!="dead_letter": raise HTTPException(409)
        s["events"].append({"stage":STAGES[s["step"]],"status":"replayed"})
        s["status"]="ready"; save(s); return s
@app.post("/runs/{id}/cancel",dependencies=[Depends(auth)])
def cancel(id:str):
    with LOCK, recovery.lock(id):
        s=load(id)
        if s["status"] not in ("ready","failed","awaiting_approval"): raise HTTPException(409)
        s["status"]="cancelled"
        s["events"].append({"stage":STAGES[s["step"]],"status":"cancelled"})
        save(s); return s
from architect_az.hr_reference import router as hr_router
app.include_router(hr_router(auth,load))
@app.post("/runs/{id}/deliver",dependencies=[Depends(auth)])
def deliver_remote(id:str):
    with LOCK, recovery.lock(id):
        s=load(id)
        if s["status"]!="complete" or not any(x.get("stage")=="Delivery approval" and x.get("status")=="human approved" for x in s["events"]): raise HTTPException(409,"Completed approved run required")
        if s["evidence"].get("Remote delivery"): return s
        from architect_az.remote_delivery import deliver
        try: s["evidence"]["Remote delivery"]=deliver(workspace(s),id)
        except Exception as ex: raise HTTPException(503,str(ex))
        save(s); return s
class CandidateApproval(BaseModel):
    digest:str
@app.post("/runs/{id}/candidate",dependencies=[Depends(auth)])
def approve_candidate(id:str,request:CandidateApproval):
    with LOCK, recovery.lock(id):
        s=load(id)
        review=s["evidence"].get("OpenHands review")
        if not review or s["status"]!="awaiting_approval" or s["step"]!=9: raise HTTPException(409,"Delivery review required")
        from architect_az.candidate import promote
        try: s["evidence"]["Approved candidate"]=promote(workspace(s),review["job"],request.digest)
        except Exception as ex: raise HTTPException(409,str(ex))
        save(s); return s
@app.get("/metrics",dependencies=[Depends(auth)])
def scrape():
    return Response(metrics.render(),media_type="text/plain; version=0.0.4")
@app.on_event("startup")
def start_worker():
    from architect_az.worker import start
    start(sys.modules[__name__])
@app.get("/",response_class=HTMLResponse)
def ui():
    from architect_az.roadmap import render
    return """<!doctype html><meta charset=utf-8><title>Architect Studio</title><style>body{font:16px system-ui;background:#f1f5f9;color:#172554;max-width:1000px;margin:40px auto;padding:20px}section{background:white;padding:24px;border-radius:14px;margin:16px 0}button,input,select,textarea{font:inherit;padding:10px;margin:5px}button{background:#1d4ed8;color:white;border:0;border-radius:6px}textarea{width:90%}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Dishari Nova | Architect Studio A-Z</h1><p>Local foundation · real tests and Git commits · fixed reference templates</p><nav><a href="#roadmap">Feature roadmap &amp; coming soon</a></nav><section><input id=t type=password placeholder="Studio token"><select id=p><option value=ai>HR policy (extractive baseline)</option><option value=nonai>Employee leave</option></select><label><input type=checkbox id=live> Live LLM and MCP</label><label><input type=checkbox id=coding> OpenHands candidate (review only)</label><textarea id=r placeholder="Business requirement"></textarea><button onclick="create()">Create project</button><input id=rid placeholder="Run ID"><button onclick="load()">Resume</button></section><section><h2 id=status>Workflow</h2><button onclick="act('advance')">Execute next / retry</button><button onclick="act('approve')">Approve current gate</button><button onclick="act(\'cancel\')">Cancel between stages</button><button onclick="act(\'replay\')">Replay dead letter</button><button onclick="act(\'deliver\')">Deliver approved run to GitHub</button><input id=digest placeholder="Reviewed candidate digest"><button onclick="call(\'/runs/\'+encodeURIComponent(el(\'rid\').value)+\'/candidate\',\'POST\',{digest:el(\'digest\').value})">Test and approve candidate</button><div id=agents style="padding:12px"></div><div id=timeline style="display:flex;flex-wrap:wrap;gap:8px"></div><pre id=out></pre></section><section><h2>HR Policy RAG</h2><input type=file id=pdf accept=".pdf"><button onclick="uploadPdf()">Upload PDF</button><input id=q placeholder="Policy question"><button onclick="askHr()">Retrieve evidence</button><details open><summary>Advanced Hybrid Search — Retrieval Explorer</summary><label>Top K <input id=topk type=number min=1 max=20 value=5></label><label>Candidates <input id=candidates type=number min=1 max=100 value=20></label><label>Vector weight <input id=vw type=number min=0 max=2 step=0.1 value=1></label><label>Keyword weight <input id=kw type=number min=0 max=2 step=0.1 value=1></label><label>RRF k <input id=rrfk type=number min=1 max=100 value=60></label><label>Min similarity <input id=sim type=number min=0 max=1 step=0.05 value=0></label><input id=sourcefilter placeholder="Optional exact PDF filename"><label><input id=rerank type=checkbox> Cross-encoder reranking (local model)</label><button onclick="advancedSearch()">Run advanced search</button><div id=rankout></div></details><pre id=hrout></pre></section><script>const el=x=>document.getElementById(x);async function hr(path,body,headers={}){try{let r=await fetch("/hr/"+encodeURIComponent(el("rid").value)+path,{method:"POST",headers:{Authorization:"Bearer "+el("t").value,...headers},body});el("hrout").textContent=JSON.stringify(await r.json(),null,2)}catch(e){el("hrout").textContent=e.message}}async function advancedSearch(){let payload={rerank:el("rerank").checked,question:el("q").value,top_k:Number(el("topk").value),candidates:Number(el("candidates").value),vector_weight:Number(el("vw").value),keyword_weight:Number(el("kw").value),rrf_k:Number(el("rrfk").value),min_similarity:Number(el("sim").value),source:el("sourcefilter").value||null};let out=el("rankout");out.textContent="Searching...";try{let res=await fetch("/hr/"+encodeURIComponent(el("rid").value)+"/search",{method:"POST",headers:{Authorization:"Bearer "+el("t").value,"Content-Type":"application/json"},body:JSON.stringify(payload)});let data=await res.json();if(!res.ok)throw Error(JSON.stringify(data));out.replaceChildren();if(!data.results.length)out.textContent="No matching evidence";data.results.forEach((r,i)=>{let card=document.createElement("article");card.style.cssText="border:1px solid #cbd5e1;padding:12px;margin:8px 0;border-radius:8px";let h=document.createElement("h3");h.textContent=(i+1)+". "+r.source+" | Page "+r.page;let p=document.createElement("p");p.textContent="Vector rank: "+(r.vector_rank??"—")+" | Keyword rank: "+(r.keyword_rank??"—")+" | Similarity: "+(r.similarity?.toFixed(4)??"—")+" | RRF: "+r.rrf.toFixed(6);if(r.reranker_rank!=null)p.textContent+=" | Fusion rank: "+r.fusion_rank+" | Reranker rank: "+r.reranker_rank+" | Cross-encoder score: "+r.reranker_score.toFixed(4);let bar=document.createElement("progress");bar.max=Math.max(...data.results.map(x=>x.rrf));bar.value=r.rrf;let excerpt=document.createElement("p");excerpt.textContent=r.excerpt;card.append(h,p,bar,excerpt);out.append(card)})}catch(e){out.textContent=e.message}}function uploadPdf(){let f=new FormData();if(!el("pdf").files[0])return;f.append("file",el("pdf").files[0]);hr("/upload",f)}function askHr(){hr("/ask",JSON.stringify({question:el("q").value}),{"Content-Type":"application/json"})}async function call(path,method='GET',body){try{let res=await fetch(path,{method,headers:{Authorization:'Bearer '+el('t').value,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});let s=await res.json();if(!res.ok)throw Error(JSON.stringify(s));el('rid').value=s.id;el('status').textContent=s.status+' | '+s.step+'/12';el('out').textContent=JSON.stringify(s,null,2);el('agents').textContent=s.evidence.Planning?'Agent dependencies: '+s.evidence.Planning.agents.join(' → ')+' | '+s.evidence.Planning.dependencies.join(' → '):'Agent planning pending';el('timeline').replaceChildren(...["Requirements","Memory","Architecture ADR","Architecture approval","Planning","Generate","Test","Evaluation","Security","Delivery approval","Git commit","Learning"].map((name,i)=>{let x=document.createElement('span');x.textContent=(i<s.step?'✓ ':i===s.step?'→ ':'')+name;x.style.cssText='padding:8px;border:1px solid #94a3b8;border-radius:6px;background:'+(i<s.step?'#dcfce7':i===s.step?'#dbeafe':'#f1f5f9');return x}))}catch(e){el('out').textContent=e.message}}function create(){call('/runs','POST',{project:el('p').value,requirement:el('r').value,live:el('live').checked,coding:el('coding').checked})}function load(){call('/runs/'+encodeURIComponent(el('rid').value))}function act(a){call('/runs/'+encodeURIComponent(el('rid').value)+'/'+a,'POST')}</script>"""+render()
