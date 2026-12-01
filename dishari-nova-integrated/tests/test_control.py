from fastapi.testclient import TestClient
from factory.app import app
from factory import control

def test_health(monkeypatch):
    monkeypatch.setattr(control,"probe",lambda url:"ready")
    def unavailable(*args,**kwargs):
        raise OSError("offline")
    monkeypatch.setattr(control.socket,"create_connection",unavailable)
    result=TestClient(app).get("/api/health").json()
    assert result=={"factory":"ready","employee":"ready","ollama":"ready","postgres":"unavailable"}

def test_framework_discovery(tmp_path):
    p=tmp_path/"sample.csproj"
    p.write_text("<Project><PropertyGroup><TargetFramework>net10.0</TargetFramework></PropertyGroup></Project>")
    assert control.frameworks(p)==["net10.0"]

def test_technology(monkeypatch):
    monkeypatch.setattr(control.shutil,"which",lambda name:None)
    result=TestClient(app).get("/api/technology").json()
    assert result["employee_frameworks"]==["net10.0"]
    assert result["dotnet_sdks"]==[]
    assert result["python"]
