from functools import lru_cache
import os
import math

@lru_cache(maxsize=1)
def model():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(os.getenv("STUDIO_RERANK_MODEL","cross-encoder/ms-marco-MiniLM-L-6-v2"),device="cpu",max_length=512,trust_remote_code=False)

def rerank(question,rows,top_k):
    if not rows: return []
    if len(rows)>20: raise ValueError("Reranking supports at most 20 candidates")
    scores=model().predict([(question,r["excerpt"]) for r in rows],batch_size=8,show_progress_bar=False)
    ranked=[]
    for i,(row,score) in enumerate(zip(rows,scores),1):
        score=float(score)
        if not math.isfinite(score): raise ValueError("Invalid reranker score")
        ranked.append(dict(row,fusion_rank=i,reranker_score=score))
    ranked.sort(key=lambda r:(-r["reranker_score"],r["fusion_rank"]))
    return [dict(r,reranker_rank=i) for i,r in enumerate(ranked[:top_k],1)]
