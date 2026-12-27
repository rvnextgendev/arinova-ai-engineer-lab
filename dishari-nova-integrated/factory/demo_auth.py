"""Local demo identity. Not a production or tenant authorization system."""
import hashlib, hmac, os, secrets, sqlite3, time, threading, re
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
 "engineering": ["Overview","Human Control Center"],
 "security_reviewer": ["Overview","Human Control Center"],
 "product_owner": ["Overview","Human Control Center"],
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
    ROLES[role].append("Human Control Center")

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
            "/observability-intelligence", "/telemetry-architecture", "/api/cost-intelligence/role-summary"
        )
        read_health = request.method == "GET" and "health" in scopes and path == "/api/cost-intelligence/role-health"
        # Separate authenticated review router enforces role, version, stage and action.
        human_review = (path == "/human-review" and request.method == "GET") or (
            re.fullmatch(r"/api/human-review(?:/[a-f0-9]{32}(?:/(?:edit|validate|decision|export|learning|evidence|publish|ci|ci-release))?|/(?:code|task))?",path)
            and request.method in {"GET","POST"})
        if not (legacy_preview or read_observability or read_health or human_review):
            return JSONResponse({"detail":"This operation requires admin authorization"},403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="SAMEORIGIN"
    response.headers["Referrer-Policy"]="no-referrer"
    return response
LOGIN_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dishari Nova Login</title>
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;padding:24px;background:radial-gradient(ellipse at top,#123042 0%,#0b1220 60%);color:#e2e8f0;font:15px system-ui,sans-serif}
main{width:100%;max-width:460px;padding:32px;border:1px solid #293b50;border-radius:16px;background:#142033;box-shadow:0 20px 65px #02061766}
h1{font-size:29px;letter-spacing:-.8px;margin:0 0 8px}
p{line-height:1.6;color:#a5b4c8}
.intro{margin:0 0 24px}
label{display:block;font-weight:600;margin:16px 0 7px}
input{width:100%;padding:13px 14px;border:1px solid #40516a;border-radius:8px;background:#0b1220;color:#f8fafc;font:inherit}
input::placeholder{color:#8795ab}
input:focus-visible,button:focus-visible{outline:2px solid #5eead4;outline-offset:3px}
button{touch-action:manipulation}
#signIn{position:relative;isolation:isolate;width:100%;margin-top:24px;min-height:48px;display:flex;align-items:center;justify-content:center;gap:10px;padding:13px 20px;border:1px solid #23a69b;border-radius:8px;background:#087f79;color:white;font:inherit;font-weight:700;cursor:pointer;box-shadow:0 4px 12px #021b2270;transition:background .18s,transform .18s,box-shadow .18s}
#signIn:not(:disabled):hover{background:#0a9689;transform:translateY(-2px);box-shadow:0 7px 20px #0a96893b}
#signIn:not(:disabled):active{transform:translateY(1px) scale(.985);box-shadow:0 2px 5px #021b2270}
#signIn:disabled{cursor:wait;background:#176a67;box-shadow:none}
#signIn[data-state="success"]{cursor:default;background:#166534;border-color:#34d399}
#signIn .spinner{width:17px;height:17px;border:2px solid #ffffff70;border-top-color:#fff;border-radius:50%;animation:spin .7s linear infinite}
#signIn .tick{font-size:18px;line-height:1}
[hidden]{display:none!important}
#msg{min-height:24px;margin:12px 0 0;font-size:14px;color:#a5b4c8}
#msg[data-state="error"]{color:#fda4af}
#msg[data-state="success"]{color:#86efac}
.demo{margin-top:24px;padding-top:19px;border-top:1px solid #293b50;font-size:13px}
.demo p{margin:5px 0}
@keyframes spin{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){#signIn{transition:none}#signIn:not(:disabled):hover,#signIn:not(:disabled):active{transform:none}#signIn .spinner{animation:none}}
@media(max-width:480px){body{padding:16px}main{padding:24px}}
</style>
</head>
<body>
<main>
<h1>Dishari Nova</h1>
<p class="intro">Sign in to your Software Factory workspace.</p>
<form id="f" method="post" action="/api/demo-auth/login" aria-busy="false">
  <label for="u">Username</label>
  <input id="u" name="username" placeholder="Username" autocomplete="username" maxlength="64" required>
  <label for="p">Password</label>
  <input id="p" name="password" type="password" placeholder="Password" autocomplete="current-password" maxlength="256" required>
  <button type="submit" id="signIn" data-state="idle">
    <span class="spinner" aria-hidden="true" hidden></span>
    <span class="tick" aria-hidden="true" hidden>&#10003;</span>
    <span id="signInLabel">Sign in</span>
  </button>
</form>
<p id="msg" role="status" aria-live="polite" aria-atomic="true"></p>
<div class="demo">
  <p><strong>Local demonstration only</strong> — username equals password.</p>
  <p>Accounts: admin, manager, developer, engineering, qa, security_reviewer, product_owner, release, devops, management.</p>
  <p>Admin runs legacy live workflows; other roles have scoped observability and live assigned Human Control Center reviews.</p>
</div>
</main>
<script>
(() => {
  const form = document.getElementById('f');
  const username = document.getElementById('u');
  const password = document.getElementById('p');
  const button = document.getElementById('signIn');
  const label = document.getElementById('signInLabel');
  const spinner = button.querySelector('.spinner');
  const tick = button.querySelector('.tick');
  const message = document.getElementById('msg');
  let busy = false;
  function setState(state, text) {
    busy = state === 'loading' || state === 'success';
    button.disabled = busy;
    button.dataset.state = state;
    form.setAttribute('aria-busy', String(state === 'loading'));
    spinner.hidden = state !== 'loading';
    tick.hidden = state !== 'success';
    label.textContent = state === 'loading' ? 'Signing in…' : state === 'success' ? 'Signed in' : 'Sign in';
    message.dataset.state = state;
    message.textContent = text;
  }
  form.addEventListener('input', () => {
    if (!busy && message.dataset.state === 'error') setState('idle', '');
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (busy) return;
    const credentials = {username: username.value, password: password.value};
    setState('loading', 'Verifying your credentials…');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 30000);
    try {
      const response = await fetch('/api/demo-auth/login', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(credentials),
        credentials: 'same-origin',
        signal: controller.signal
      });
      if (response.ok) {
        setState('success', 'Sign-in successful. Opening your workspace…');
        // Briefly acknowledge the successful server response before navigation.
        setTimeout(() => location.replace('/'), 300);
      } else {
        const detail = response.status === 401 ? 'Incorrect username or password. Please try again.'
          : response.status === 429 ? 'Too many sign-in attempts. Wait a minute and try again.'
          : response.status === 403 ? 'Sign-in is available only in the enabled local demo.'
          : 'Unable to sign in. Please try again.';
        setState('error', detail);
        if (response.status === 401) { password.focus(); password.select(); }
      }
    } catch (error) {
      setState('error', error.name === 'AbortError'
        ? 'Sign-in timed out. Check the factory service and try again.'
        : 'Factory service unavailable. Check the connection and try again.');
    } finally {
      clearTimeout(timer);
    }
  });
})();
</script>
</body>
</html>"""

