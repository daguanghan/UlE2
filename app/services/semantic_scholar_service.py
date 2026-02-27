from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx


class SemanticScholarService:
    def __init__(
        self,
        base_url: str = "https://api.semanticscholar.org/graph/v1/paper/search",
        api_key: Optional[str] = None,
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key or os.environ.get("SEMANTIC_SCHOLAR_API_KEY")

    async def search(self, query: str, max_results: int = 6) -> List[Dict[str, Any]]:
        params = {
            "query": query,
            "limit": max_results,
            "fields": "title,url,abstract,year,venue,authors,paperId",
        }
        headers = {"x-api-key": self.api_key} if self.api_key else {}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(self.base_url, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
        results: List[Dict[str, Any]] = []
        for item in payload.get("data", []) or []:
            title = item.get("title") or ""
            url = item.get("url") or ""
            paper_id = item.get("paperId") or ""
            if not url and paper_id:
                url = f"https://www.semanticscholar.org/paper/{paper_id}"
            if not url:
                continue
            abstract = item.get("abstract") or ""
            year = item.get("year")
            venue = item.get("venue") or ""
            if abstract:
                content = abstract
            else:
                bits = []
                if year:
                    bits.append(f"year: {year}")
                if venue:
                    bits.append(f"venue: {venue}")
                content = " | ".join(bits)
            results.append(
                {
                    "url": url,
                    "title": title or url,
                    "content": content,
                    "score": None,
                    "year": year,
                    "venue": venue,
                }
            )
        return results
