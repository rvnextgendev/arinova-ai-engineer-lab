import os
import pytest
from fastapi.testclient import TestClient
from architect_az import app as studio
from factory import policy_hybrid

@pytest.mark.skipif(not os.getenv("ARINOVA_POLICY_DSN"),reason="requires pgvector integration service")
def test_pdf_hybrid(tmp_path,monkeypatch):
    from reportlab.pdfgen import canvas
    monkeypatch.setattr(studio,"DATA",tmp_path)
    monkeypatch.setenv("STUDIO_TOKEN","hr-test-token")
    monkeypatch.setattr(policy_hybrid,"embed",lambda text:"["+ ",".join(["1"]+["0"]*767)+"]")
    pdf=tmp_path/"policy.pdf"
    c=canvas.Canvas(str(pdf));c.drawString(50,700,"Annual leave entitlement is twenty days.");c.save()
    with TestClient(studio.app,headers={"Authorization":"Bearer hr-test-token"}) as client:
        def create():
            return client.post("/runs",json={"project":"ai","requirement":"HR policy"}).json()["id"]
        first,second=create(),create()
        with pdf.open("rb") as f:
            r=client.post(f"/hr/{first}/upload",files={"file":("policy.pdf",f,"application/pdf")})
        assert r.status_code==200,r.text
        r=client.post(f"/hr/{first}/ask",json={"question":"annual leave"})
        assert r.status_code==200,r.text
        assert r.json()["citations"][0]["page"]==1
        assert "twenty days" in r.json()["citations"][0]["excerpt"]
        assert client.post(f"/hr/{second}/ask",json={"question":"annual leave"}).json()["citations"]==[]
        r=client.post(f"/hr/{first}/search",json={"question":"annual leave","vector_weight":1,"keyword_weight":2})
        assert r.status_code==200,r.text
        row=r.json()["results"][0]
        assert row["vector_rank"]==row["keyword_rank"]==1
        assert row["rrf"]==pytest.approx(3/61)
        assert row["page"]==1
        assert client.post(f"/hr/{second}/search",json={"question":"annual leave"}).json()["results"]==[]
        assert client.post(f"/hr/{first}/search",json={"question":"annual leave","source":"missing.pdf"}).json()["results"]==[]
        assert client.post(f"/hr/{first}/search",json={"question":"annual leave","vector_weight":0,"keyword_weight":0}).status_code==400
