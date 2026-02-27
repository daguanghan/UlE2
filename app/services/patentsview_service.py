from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import httpx


class PatentsViewService:
    def __init__(
        self,
        base_url: str = "https://api.patentsview.org/patents/query",
        api_key: Optional[str] = None,
    ) -> None:
        self.base_url = base_url
        self.api_key = api_key or os.environ.get("PATENTSVIEW_API_KEY")

    async def search(self, query: str, max_results: int = 8) -> List[Dict[str, Any]]:
        q = {"_text_any": {"patent_title": query, "patent_abstract": query}}
        fields = ["patent_title", "patent_number", "patent_date", "patent_abstract"]
        options = {"per_page": max_results}
        params = {
            "q": json.dumps(q),
            "f": json.dumps(fields),
            "o": json.dumps(options),
        }
        headers = {"X-Api-Key": self.api_key} if self.api_key else {}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(self.base_url, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
        items = payload.get("patents") or payload.get("results") or []
        results: List[Dict[str, Any]] = []
        for item in items:
            title = item.get("patent_title") or item.get("title") or ""
            number = item.get("patent_number") or item.get("number") or ""
            date = item.get("patent_date") or item.get("date") or ""
            abstract = item.get("patent_abstract") or item.get("abstract") or ""
            url = item.get("patent_url") or item.get("url") or ""
            if not url and number:
                url = f"https://patents.google.com/patent/{number}"
            if not url:
                continue
            if abstract:
                content = abstract
            else:
                bits = []
                if date:
                    bits.append(f"date: {date}")
                content = " | ".join(bits)
            results.append(
                {
                    "url": url,
                    "title": title or url,
                    "content": content,
                    "score": None,
                }
            )
        return results
