import json, sqlite3, uuid, datetime, os
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
router=APIRouter(prefix='/api/studio')
DB=Path(os.getenv('DISHARI_STUDIO_DB',str(Path(__file__).parent/'studio.db')))
SCENARIOS={'traditional':['requirements','architecture','employee CRUD','unit tests','delivery review'],'legacy':['inventory','dependency analysis','migration plan','regression tests','delivery review'],'ai':['requirements','document ingestion','retrieval','model evaluation','delivery review'],'upgrade':['baseline','impact analysis','format extension','regression tests','delivery review']}
PROVIDERS={'model':['extractive','ollama'],'workflow':['local','dry_run'],'coding':['manual'],'delivery':['manual','github_actions']}
def connect():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT,scenario TEXT,requirements TEXT,plan TEXT,status TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS events(project TEXT,at TEXT,event TEXT)'); return c
def event(c,id,msg): c.execute('INSERT INTO events VALUES(?,?,?)',(id,datetime.datetime.now(datetime.timezone.utc).isoformat(),msg))
class Project(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    scenario:str
    requirements:str=Field(min_length=1,max_length=10000)
@router.get('/catalog')
def catalog(): return {'scenarios':SCENARIOS,'providers':PROVIDERS,'external_pending':['Backstage','Kestra','OpenHands','LangGraph','MCP','Deep Agents','pgvector','Keycloak','OPA','Grafana']}
@router.post('/projects')
def create(p:Project):
    if p.scenario not in SCENARIOS: raise HTTPException(400,'Unknown scenario')
    id=str(uuid.uuid4()); plan=SCENARIOS[p.scenario]
    with connect() as c:
        c.execute('INSERT INTO projects VALUES(?,?,?,?,?,?)',(id,p.name,p.scenario,p.requirements,json.dumps(plan),'awaiting_approval')); event(c,id,'Plan created')
    return {'id':id,'plan':plan,'status':'awaiting_approval'}
@router.get('/projects')
def projects():
    with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM projects ORDER BY rowid DESC')]
class Decision(BaseModel):
    approve:bool
@router.post('/projects/{id}/decision')
def decide(id:str,d:Decision):
    with connect() as c:
        status='approved' if d.approve else 'rejected'
        if c.execute('UPDATE projects SET status=? WHERE id=? AND status=?',(status,id,'awaiting_approval')).rowcount!=1: raise HTTPException(409,'No pending approval')
        event(c,id,status)
    return {'status':status}
@router.get('/projects/{id}/events')
def events(id:str):
    with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM events WHERE project=? ORDER BY rowid',(id,))]
