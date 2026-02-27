from __future__ import annotations

from typing import Any, Dict, List

import httpx


class OpenAlexService:
    def __init__(self, base_url: str = "https://api.openalex.org/works"):
        self.base_url = base_url

    async def search(self, query: str, max_results: int = 6) -> List[Dict[str, Any]]:
        params = {"search": query, "per-page": max_results}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(self.base_url, params=params)
            resp.raise_for_status()
            payload = resp.json()
        results = []
        for item in payload.get("results", []) or []:
            title = item.get("display_name") or item.get("title") or ""
            url = (
                (item.get("primary_location") or {}).get("landing_page_url")
                or item.get("id")
                or ""
            )
            if not url:
                continue
            year = item.get("publication_year")
            venue = (item.get("host_venue") or {}).get("display_name") or ""
            content_bits = []
            if item.get("publication_date"):
                content_bits.append(f"published: {item.get('publication_date')}")
            if venue:
                content_bits.append(f"venue: {venue}")
            content = " | ".join(content_bits)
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
