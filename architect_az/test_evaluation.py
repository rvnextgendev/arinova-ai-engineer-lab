from architect_az.evaluation import evaluate

def test_correction():
    responses=iter(["bad",'{"score":9,"gaps":[],"recommendation":"review"}'])
    result=evaluate("requirement",{},lambda _:{"text":next(responses)})
    assert len(result["attempts"])==2
    assert not result["needs_revision"]
    assert result["advisory_only"]

def test_invalid():
    result=evaluate("requirement",{},lambda _:{"text":"{}"})
    assert result["needs_revision"]
    assert result["assessment"] is None
