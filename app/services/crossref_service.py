from __future__ import annotations

import os
from typing import Any, Dict, Optional

import httpx


class CrossrefService:
    def __init__(
        self,
        base_url: str = "https://api.crossref.org/works",
        mailto: Optional[str] = None,
        timeout: int = 20,
    ) -> None:
        self.base_url = base_url
        self.mailto = mailto or os.environ.get("CROSSREF_MAILTO") or os.environ.get("UNPAYWALL_EMAIL")
        self.timeout = timeout

    async def lookup_by_title(self, title: str) -> Optional[Dict[str, Any]]:
        title = (title or "").strip()
        if len(title) < 6:
            return None
        params = {
            "query.title": title,
            "rows": 1,
            "select": "DOI,title,container-title,issued,published-print,published-online,created",
        }
        if self.mailto:
            params["mailto"] = self.mailto
        headers = {"User-Agent": f"ultraevolve/1.0 (mailto:{self.mailto})"} if self.mailto else {"User-Agent": "ultraevolve/1.0"}
        async with httpx.AsyncClient(timeout=self.timeout, headers=headers) as client:
            resp = await client.get(self.base_url, params=params)
            resp.raise_for_status()
            payload = resp.json()
        items = (payload.get("message") or {}).get("items") or []
        if not items:
            return None
        item = items[0] or {}
        doi = item.get("DOI") or ""
        venue = ""
        container = item.get("container-title") or []
        if isinstance(container, list) and container:
            venue = container[0] or ""
        year = _extract_year(item)
        return {"doi": doi, "venue": venue, "year": year}


def _extract_year(item: Dict[str, Any]) -> Optional[int]:
    for key in ("issued", "published-print", "published-online", "created"):
        parts = (item.get(key) or {}).get("date-parts") or []
        if parts and isinstance(parts, list) and parts[0]:
            value = parts[0][0]
            try:
                return int(value)
            except Exception:
                return None
    return None
