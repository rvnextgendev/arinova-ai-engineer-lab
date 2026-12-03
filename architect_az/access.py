import os
from fastapi import HTTPException
from contextvars import ContextVar
principal=ContextVar("studio_principal",default=None)
def authenticate(header):
    if os.getenv("ARINOVA_AUTH_MODE")!="oidc": raise ValueError("OIDC configuration required")
    from factory.enterprise_auth import authenticate as verify
    p=verify(header)
    if not isinstance(p.get("projects"),list) or not isinstance(p.get("roles"),list): raise ValueError("Invalid claims")
    return p
def scope():
    p=principal.get()
    return p["sub"] if p else "local"
def check(state):
    p=principal.get()
    if p and state.get("owner")!=p["sub"]: raise HTTPException(404)
def permit(p,method,path):
    roles=set(p["roles"])
    if "admin" in roles: return True
    if method=="GET": return bool(roles & {"viewer","developer","quality","approver","release"})
    if path.endswith(("/approve","/candidate")): return "approver" in roles
    if path.endswith("/deliver"): return "release" in roles
    return "developer" in roles
