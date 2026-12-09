import io,json,re,sqlite3,time
from pathlib import Path
from typing import Protocol
from fastapi import APIRouter,HTTPException
from factory import studio
router=APIRouter(prefix='/api/engine')
class Workflow(Protocol):
    def execute(self,scenario:str)->list[dict]: ...
class LocalWorkflow:
    def execute(self,scenario):
        from factory.app import parse
        results=[]
        def check(name,fn):
            start=time.monotonic()
            try:
                if not fn(): raise ValueError('check failed')
                results.append(dict(stage=name,status='passed',seconds=round(time.monotonic()-start,4)))
            except Exception as e: results.append(dict(stage=name,status='failed',error=str(e)))
        if scenario=='traditional':
            def crud():
                with sqlite3.connect(':memory:') as c:
                    c.execute('create table employee(id integer primary key,name text)'); c.execute('insert into employee values(1,?)',('Demo',)); c.execute('update employee set name=? where id=1',('Updated',)); return c.execute('select name from employee').fetchone()[0]=='Updated'
            check('Non-AI database smoke test',crud)
        elif scenario=='legacy':
            check('Inspect .NET sample project',lambda:'<TargetFramework>' in (Path(__file__).parents[1]/'examples/employee/Employee.csproj').read_text())
            check('Inventory source files',lambda:bool(list((Path(__file__).parents[1]/'examples').rglob('*.cs'))))
        elif scenario=='ai':
            check('Policy ingestion',lambda:bool(parse('policy.txt',b'Annual leave is 20 days.')))
            check('Hybrid retrieval',lambda:rank('annual leave',[('policy','1','Annual leave is 20 days'),('other','1','Travel expenses')])[0][0]=='policy')
        elif scenario=='upgrade':
            check('TXT regression',lambda:bool(parse('a.txt',b'Policy')))
            check('CSV extension',lambda:bool(parse('a.csv',b'name,days\nleave,20')))
            def excel():
                from openpyxl import Workbook
                w=Workbook(); w.active.append(['leave',20]); b=io.BytesIO(); w.save(b); return bool(parse('a.xlsx',b.getvalue()))
            check('Excel extension',excel)
        return results
class DryRunWorkflow:
    def execute(self,scenario): return [dict(stage='Plan only',status='skipped')]
from factory.providers import registry
def rank(question,rows):
    def tokens(s): return set(re.findall(r'\w+',s.lower()))
    def grams(s):
        s=s.lower(); return {s[i:i+3] for i in range(len(s)-2)}
    q=tokens(question); g=grams(question); scores={}
    for metric in [lambda r:len(q & tokens(r[2])),lambda r:len(g & grams(r[2]))/max(1,len(g | grams(r[2])))]:
        for i,(idx,score) in enumerate(sorted(((i,metric(r)) for i,r in enumerate(rows)),key=lambda x:-x[1]),1):
            if score>0:scores[idx]=scores.get(idx,0)+1/(60+i)
    return [rows[i] for i in sorted(scores,key=lambda i:-scores[i])[:4]]
@router.get('/providers')
def providers(): return {'workflow':registry.names('workflow'),'retrieval':registry.names('retrieval'),'external_status':'optional infrastructure; not wired into execution'}
@router.post('/run/{id}')
def run(id:str,provider:str='local'):
    try: workflow=registry.resolve('workflow',provider)
    except KeyError: raise HTTPException(400,'Unknown or disabled workflow')
    with studio.connect() as c:
        row=c.execute('select scenario,status from projects where id=?',(id,)).fetchone()
        if not row or row['status']!='approved': raise HTTPException(409,'Approved plan required')
        if c.execute("update projects set status='running' where id=? and status='approved'",(id,)).rowcount!=1: raise HTTPException(409,'Already running')
        studio.event(c,id,'Execution started: '+provider)
    try:
        from factory.acceptance import execute_checked
        results=execute_checked(workflow(),row['scenario'])
    except Exception: results=[{'stage':'execution','status':'failed'}]
    status='failed' if not results or any(r['status']=='failed' for r in results) else ('validated' if all(r['status']=='passed' for r in results) else 'planned')
    with studio.connect() as c:
        c.execute('update projects set status=? where id=?',(status,id)); studio.event(c,id,json.dumps(results))
    return {'status':status,'results':results,'deployment':'not performed'}
