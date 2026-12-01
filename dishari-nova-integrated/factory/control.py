import sys, shutil, subprocess, urllib.request, socket
from pathlib import Path
from xml.etree import ElementTree as ET
from fastapi import APIRouter
router=APIRouter(prefix="/api")
ROOT=Path(__file__).resolve().parents[1]

def probe(url):
    try:
        with urllib.request.urlopen(url,timeout=2) as response:
            return "ready" if response.status==200 else "unavailable"
    except Exception:
        return "unavailable"

@router.get("/health")
def health():
    try:
        with socket.create_connection(("127.0.0.1",5433),timeout=1):
            postgres="port reachable"
    except OSError:
        postgres="unavailable"
    return {"factory":"ready","employee":probe("http://localhost:5080/api/employees"),
            "ollama":probe("http://localhost:11434/api/tags"),"postgres":postgres}

def frameworks(path):
    return [e.text for e in ET.parse(path).iter() if e.tag.split("}")[-1] in ("TargetFramework","TargetFrameworks") and e.text]

@router.get("/technology")
def technology():
    sdk=[]
    if shutil.which("dotnet"):
        try:
            sdk=subprocess.run(["dotnet","--list-sdks"],capture_output=True,text=True,timeout=5,check=True).stdout.splitlines()
        except (OSError,subprocess.SubprocessError):
            pass
    return {"python":sys.version.split()[0],"dotnet_sdks":sdk,
            "employee_frameworks":frameworks(ROOT/"examples/employee/Employee.csproj"),
            "node_available":bool(shutil.which("node")),"java_available":bool(shutil.which("java"))}
