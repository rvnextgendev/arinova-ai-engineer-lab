import os, secrets
from pathlib import Path
from fastapi import APIRouter, HTTPException, Header, Depends
from pydantic import BaseModel
from factory.learning_v06 import Store, RULES

def authorize(x_learning_token: str = Header(default="")):
    token=os.getenv("DISHARI_LEARNING_TOKEN","")
    if os.getenv("DISHARI_LEARNING_V06","0")!="1" or not token or not secrets.compare_digest(token,x_learning_token):
        raise HTTPException(403,"Learning pilot disabled or unauthorized")

router=APIRouter(prefix="/api/learning-v06",dependencies=[Depends(authorize)])
def store():
    return Store(os.getenv("DISHARI_LEARNING_V06_DB",str(Path(__file__).parent/"learning_v06.db")))
def call(fn,*args):
    try: return fn(*args)
    except (ValueError,KeyError) as e: raise HTTPException(409,str(e)) from e
class Failure(BaseModel):
    category: str
class Approval(BaseModel):
    reviewer: str
@router.get("/snapshot")
def snapshot(): return store().snapshot()
@router.get("/categories")
def categories(): return RULES
@router.post("/candidates")
def propose(body:Failure): return {"id":call(store().propose,body.category)}
@router.get("/candidates/{v}/diff")
def compare(v:int): return {"diff":call(store().compare,v)}
@router.post("/candidates/{v}/validate")
def validate(v:int): return {"static_validated":call(store().validate,v),"sandbox_executed":False}
@router.post("/candidates/{v}/publish")
def publish(v:int,body:Approval):
    call(store().publish,v,body.reviewer)
    return {"pilot_published":True,"production_published":False}
@router.post("/rollback/{skill}")
def rollback(skill:str):
    call(store().rollback,skill)
    return {"rolled_back":True}
@router.get("/skills/{skill}")
def resolve(skill:str): return {"markdown":call(store().resolve,skill),"scope":"pilot"}
