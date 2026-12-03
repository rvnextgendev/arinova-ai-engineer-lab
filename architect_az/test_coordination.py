from architect_az import coordination

def test_specialist_handoffs(monkeypatch):
    calls=[]
    def fake(messages):
        calls.append(messages)
        return {"text":"response "+str(len(calls))}
    monkeypatch.setattr(coordination,"chat",fake)
    result=coordination.run("Build leave API",[{"lesson":"validate balance"}])
    assert len(calls)==3
    assert "validate balance" in calls[0][1]["content"]
    assert "response 1" in calls[1][1]["content"]
    assert "response 2" in calls[2][1]["content"]
    assert result["review"]["text"]=="response 3"
