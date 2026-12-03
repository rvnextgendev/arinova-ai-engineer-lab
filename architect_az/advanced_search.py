import re
from factory import policy_hybrid

def search(conn,domain,question,*,top_k=5,candidates=20,vector_weight=1.0,keyword_weight=1.0,rrf_k=60,source=None,min_similarity=0.0):
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}",domain) or not question.strip(): raise ValueError("Invalid query")
    if not 1<=top_k<=20 or not top_k<=candidates<=100 or not 1<=rrf_k<=100 or not 0<=min_similarity<=1 or not 0<=vector_weight<=2 or not 0<=keyword_weight<=2 or vector_weight+keyword_weight==0: raise ValueError("Invalid search settings")
    v=policy_hybrid.embed(question)
    rows=conn.execute("""
    WITH scoped AS (SELECT * FROM factory_policy_chunks WHERE domain=%s AND (%s::text IS NULL OR source=%s)),
    vc AS (SELECT id,1-(embedding <=> %s::vector) similarity FROM scoped ORDER BY embedding <=> %s::vector,id LIMIT %s),
    vr AS (SELECT id,similarity,row_number() OVER(ORDER BY similarity DESC,id) rank FROM vc WHERE similarity >= %s),
    kc AS (SELECT id,ts_rank_cd(to_tsvector('english',body),websearch_to_tsquery('english',%s)) score FROM scoped WHERE to_tsvector('english',body) @@ websearch_to_tsquery('english',%s) ORDER BY score DESC,id LIMIT %s),
    kr AS (SELECT id,score,row_number() OVER(ORDER BY score DESC,id) rank FROM kc),
    fused AS (SELECT coalesce(vr.id,kr.id) id,vr.rank vector_rank,kr.rank keyword_rank,vr.similarity,kr.score keyword_score,coalesce(%s::float/(%s+vr.rank),0)+coalesce(%s::float/(%s+kr.rank),0) rrf FROM vr FULL JOIN kr USING(id))
    SELECT scoped.id,source,page,body,vector_rank,keyword_rank,similarity,keyword_score,rrf FROM fused JOIN scoped USING(id) WHERE rrf>0 ORDER BY rrf DESC,scoped.id LIMIT %s
    """,(domain,source,source,v,v,candidates,min_similarity,question,question,candidates,vector_weight,rrf_k,keyword_weight,rrf_k,top_k)).fetchall()
    return [{"id":r[0],"source":r[1],"page":r[2],"excerpt":r[3],"vector_rank":r[4],"keyword_rank":r[5],"similarity":float(r[6]) if r[6] is not None else None,"keyword_score":float(r[7]) if r[7] is not None else None,"rrf":float(r[8])} for r in rows]
