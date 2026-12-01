from fastapi.testclient import TestClient
from factory.app import app
from factory import studio
import pytest
@pytest.mark.parametrize('scenario',list(studio.SCENARIOS))
def test_plan(tmp_path,monkeypatch,scenario):
    monkeypatch.setattr(studio,'DB',tmp_path/'studio.db')
    c=TestClient(app)
    p=c.post('/api/studio/projects',json={'name':'Demo','scenario':scenario,'requirements':'Business need'}).json()
    assert p['status']=='awaiting_approval'
    url='/api/studio/projects/'+p['id']
    assert c.post(url+'/decision',json={'approve':True}).json()['status']=='approved'
    assert c.post(url+'/decision',json={'approve':False}).status_code==409
    assert len(c.get(url+'/events').json())==2
