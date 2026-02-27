from __future__ import annotations

from typing import Any, Dict, List

from rank_bm25 import BM25Okapi


class RerankService:
    def rerank(self, query: str, docs: List[Dict[str, Any]], top_k: int = 6) -> List[Dict[str, Any]]:
        corpus = [ (d.get("content") or d.get("title") or "") for d in docs ]
        tokenized_corpus = [c.split() for c in corpus]
        bm25 = BM25Okapi(tokenized_corpus)
        scores = bm25.get_scores(query.split())
        indexed = list(enumerate(docs))
        indexed.sort(key=lambda x: scores[x[0]], reverse=True)
        reranked: List[Dict[str, Any]] = []
        for idx, doc in indexed[:top_k]:
            doc = dict(doc)
            doc["score"] = float(scores[idx])
            reranked.append(doc)
        return reranked
