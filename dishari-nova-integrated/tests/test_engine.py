from fastapi.testclient import TestClient
from factory.app import app
from factory import studio
import pytest
@pytest.mark.parametrize('scenario',['traditional','legacy','ai','upgrade'])
def test_run(tmp_path,monkeypatch,scenario):
    monkeypatch.setattr(studio,'DB',tmp_path/'studio.db'); c=TestClient(app)
    id=c.post('/api/studio/projects',json={'name':'Demo','scenario':scenario,'requirements':'Test'}).json()['id']
    assert c.post('/api/engine/run/'+id).status_code==409
    assert c.post('/api/studio/projects/'+id+'/decision',json={'approve':True}).status_code==200
    r=c.post('/api/engine/run/'+id); assert r.json()['status']=='validated',r.text
    assert c.post('/api/engine/run/'+id).status_code==409
def test_switch(tmp_path,monkeypatch):
    monkeypatch.setattr(studio,'DB',tmp_path/'studio.db'); c=TestClient(app)
    id=c.post('/api/studio/projects',json={'name':'Demo','scenario':'ai','requirements':'Test'}).json()['id']
    c.post('/api/studio/projects/'+id+'/decision',json={'approve':True})
    assert c.post('/api/engine/run/'+id+'?provider=dry_run').json()['status']=='planned'
