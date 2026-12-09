import pytest
from factory import advanced_rag as rag

def test_chunks():
    assert rag.chunks("a"*1600) == ["a"*1500, "a"*400]

def test_fusion():
    a=(1,"a","1","a")
    b=(2,"b","1","b")
    c=(3,"c","1","c")
    assert rag.fuse([a,b],[c,b])[0] == b

def test_vector_validation():
    assert rag.vector_literal([1.0]*768)
    with pytest.raises(ValueError):
        rag.vector_literal([1.0])
    with pytest.raises(ValueError):
        rag.vector_literal([float("nan")]*768)

def test_embedding_request(monkeypatch):
    def fake(path,payload):
        assert path == "/api/embed"
        assert payload["input"] == ["hello"]
        return {"embeddings": [[1.0]*768]}
    monkeypatch.setattr(rag,"ollama",fake)
    assert len(rag.embed(["hello"])) == 1

def test_reranking(monkeypatch):
    class Fake:
        def predict(self,pairs):
            return [0.1,0.9]
    monkeypatch.setattr(rag,"cross_encoder",lambda:Fake())
    assert rag.rerank("q",[(1,"a","1","a"),(2,"b","1","b")])[0][0] == 2

def test_judge(monkeypatch):
    monkeypatch.setattr(rag,"ollama",lambda *_: {"response": '{"grounded":false,"relevant":true,"reason":"Unsupported"}'})
    assert rag.evaluate("q","a","e")["grounded"] is False

def test_auth(monkeypatch):
    monkeypatch.setenv("DISHARI_RAG_TOKEN","test-token")
    with pytest.raises(rag.HTTPException) as exc:
        rag.authorize("Bearer wrong")
    assert exc.value.status_code == 401
    rag.authorize("Bearer test-token")
