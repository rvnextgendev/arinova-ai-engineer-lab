from fastapi.testclient import TestClient
from factory import app as m
def test_flow(tmp_path,monkeypatch):
    monkeypatch.setattr(m,'DB',tmp_path/'test.db')
    c=TestClient(m.app)
    assert c.get('/').status_code==200
    assert 'DISHARI NOVA' in c.get('/').text
    assert c.post('/api/upload',files={'file':('policy.txt',b'Annual leave is 20 days.')}).status_code==200
    r=c.post('/api/ask',json={'question':'Annual leave'}).json()
    assert '20 days' in r['answer']
    assert r['sources'][0]['file']=='policy.txt'
    assert c.post('/api/upload',files={'file':('policy.txt',b'Annual leave is 25 days.')}).status_code==200
    assert '25 days' in c.post('/api/ask',json={'question':'Annual leave'}).json()['answer']
    assert c.post('/api/upload',files={'file':('data.csv',b'policy,days\nsick,10')}).status_code==200
    assert c.post('/api/upload',files={'file':('bad.exe',b'x')}).status_code==400
