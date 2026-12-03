from architect_az import reranker
def test_rank_changes(monkeypatch):
    class Model:
        def predict(self,pairs,**kwargs):
            assert pairs==[("leave","general"),("leave","specific")]
            return [-1,4]
    monkeypatch.setattr(reranker,"model",lambda:Model())
    result=reranker.rerank("leave",[{"excerpt":"general","rrf":0.04},{"excerpt":"specific","rrf":0.03}],1)
    assert result[0]["fusion_rank"]==2
    assert result[0]["reranker_rank"]==1
    assert result[0]["reranker_score"]==4
