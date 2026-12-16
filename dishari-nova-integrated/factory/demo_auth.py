"""Local demo identity. Not a production or tenant authorization system."""
import hashlib, hmac, os, secrets, sqlite3, time, threading
from collections import deque
_attempts = deque()
_attempt_lock = threading.Lock()
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse, HTMLResponse
from pydantic import BaseModel

router = APIRouter(prefix="/api/demo-auth")
ROLES = {
 "admin": ["*"],
 "manager": ["Overview","Engineering","Requirement Approval & Execution","Management","Quality & Delivery","Implementation Tracker","Application Showcase"],
 "developer": ["Overview","Code Generation","GitHub Autonomy","Engineering Intelligence","Agent Studio","Skill Studio","Failure Studio","Execution Settings & Recovery","Application Showcase","AI Assistant","Non-AI App","Providers"],
 "qa": ["Overview","Quality & Delivery","Implementation Tracker","Application Showcase"],
 "devops": ["Overview","DevOps & Release Management","Providers","Enterprise Integrations"],
 "management": ["Overview","Management","Quality & Delivery","Implementation Tracker"],
 "release": ["Overview","DevOps & Release Management","Quality & Delivery"],
}
# The legacy menus remain role previews; this new surface has dedicated,
# server-enforced read-only scopes. Admin retains the existing full workflows.
OBSERVABILITY_MENU = "Observability & Cost Intelligence"
OBSERVABILITY_SCOPES = {
    "manager": ("quality", "cost"),
    "management": ("quality", "cost"),
    "developer": ("quality", "performance"),
    "qa": ("quality", "validation"),
    "devops": ("quality", "performance", "health"),
    "release": ("quality", "validation", "health"),
}
for role in OBSERVABILITY_SCOPES:
    ROLES[role].append(OBSERVABILITY_MENU)

def observability_scopes(role):
    return OBSERVABILITY_SCOPES.get(role, ())

def enabled():
    return os.getenv("DISHARI_DEMO_LOGIN") == "1"
def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000).hex()
def db():
    c=sqlite3.connect(os.getenv("DISHARI_DEMO_AUTH_DB","demo-auth.db"))
    c.execute("CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL, password_hash TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, expires REAL NOT NULL)")
    return c
def seed():
    with db() as c:
        for name in ROLES:
            if not c.execute("SELECT 1 FROM users WHERE username=?",(name,)).fetchone():
                salt=secrets.token_bytes(16)
                c.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?)",(name,name,salt,digest(name,salt)))
def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()
def identity(request):
    token=request.cookies.get("nova_demo_session","")
    if not token: return None
    with db() as c:
        row=c.execute("SELECT u.username,u.role FROM sessions s JOIN users u ON u.username=s.username WHERE s.token_hash=? AND s.expires>?",(token_hash(token),time.time())).fetchone()
    return {"username":row[0],"role":row[1],"menus":ROLES.get(row[1],[])} if row else None
def local(request):
    return (request.client and request.client.host in ("127.0.0.1","::1")
            and request.url.hostname in ("localhost","127.0.0.1","::1"))
def origin_ok(request):
    return request.headers.get("origin")==str(request.base_url).rstrip("/")
class Credentials(BaseModel):
    username:str
    password:str
@router.post("/login")
def login(request:Request, data:Credentials):
    if not enabled() or not local(request) or not origin_ok(request): raise HTTPException(403)
    if len(data.username)>64 or len(data.password)>256: raise HTTPException(400,"Invalid credentials")
    with _attempt_lock:
        now=time.monotonic()
        while _attempts and _attempts[0]<now-60: _attempts.popleft()
        if len(_attempts)>=20: raise HTTPException(429,"Too many login attempts")
        _attempts.append(now)
    seed()
    with db() as c:
        row=c.execute("SELECT salt,password_hash FROM users WHERE username=?",(data.username,)).fetchone()
        if not row or not hmac.compare_digest(digest(data.password,row[0]),row[1]): raise HTTPException(401,"Invalid credentials")
        token=secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<=?",(time.time(),))
        c.execute("DELETE FROM sessions WHERE token_hash=?",(token_hash(request.cookies.get("nova_demo_session","")),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)",(token_hash(token),data.username,time.time()+28800))
    response=JSONResponse({"ok":True})
    response.set_cookie("nova_demo_session",token,httponly=True,samesite="strict",max_age=28800)
    return response
@router.get("/me")
def me(request:Request):
    if not enabled(): return {"enabled":False,"menus":["*"]}
    user=identity(request)
    if not user: raise HTTPException(401)
    return {"enabled":True,**user,"observability_scopes":list(observability_scopes(user["role"])) if user["role"]!="admin" else ["*"]}
@router.post("/logout")
def logout(request:Request):
    if not local(request) or not origin_ok(request): raise HTTPException(403)
    with db() as c: c.execute("DELETE FROM sessions WHERE token_hash=?",(token_hash(request.cookies.get("nova_demo_session","")),))
    response=JSONResponse({"ok":True});response.delete_cookie("nova_demo_session");return response
async def guard(request,call_next):
    if not enabled(): return await call_next(request)
    if not local(request): return JSONResponse({"detail":"Local demo only"},403)
    if request.method not in ("GET","HEAD","OPTIONS") and not origin_ok(request):
        return JSONResponse({"detail":"Same-origin request required"},403)
    path=request.url.path
    if path in ("/login","/api/demo-auth/login"): return await call_next(request)
    user=identity(request)
    if not user:
        return JSONResponse({"detail":"Login required"},401) if path.startswith("/api/") else RedirectResponse("/login",303)
    request.state.demo_identity = user
    # Explicitly allow only the new role-observability read endpoints.
    # Never grant legacy execution, approval, job details, pricing or budget writes.
    if user["role"] != "admin":
        legacy_preview = path in ("/", "/api/demo-auth/me", "/api/demo-auth/logout")
        scopes = observability_scopes(user["role"])
        read_observability = request.method == "GET" and bool(scopes) and path in (
            "/observability-intelligence", "/api/cost-intelligence/role-summary"
        )
        read_health = request.method == "GET" and "health" in scopes and path == "/api/cost-intelligence/role-health"
        if not (legacy_preview or read_observability or read_health):
            return JSONResponse({"detail":"This operation requires admin authorization"},403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="SAMEORIGIN"
    response.headers["Referrer-Policy"]="no-referrer"
    return response
LOGIN_HTML = """<!doctype html><meta charset=utf-8><title>Dishari Nova Login</title><style>body{background:#0b1220;color:#e2e8f0;font:16px system-ui;max-width:440px;margin:10vh auto;padding:24px}input,button{display:block;width:100%;padding:12px;margin:12px 0;box-sizing:border-box}button{background:#087f79;color:white;border:0}</style><h1>Dishari Nova</h1><p>Local demonstration only. Username equals password for this localhost demonstration. Accounts: admin, manager, developer, qa, devops, management, release. Admin runs live workflows; other roles have scoped read-only observability and workflow previews.</p><form id=f><label for=u>Username</label><input id=u placeholder=Username autocomplete=username required><label for=p>Password</label><input id=p type=password placeholder=Password autocomplete=current-password required><button>Sign in</button></form><p id=msg role=alert></p><script>f.onsubmit=async e=>{e.preventDefault();try{let r=await fetch('/api/demo-auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:u.value,password:p.value})});if(r.ok)location.href='/';else msg.textContent='Login failed'}catch(e){msg.textContent='Service unavailable'}};</script>"""
