from __future__ import annotations

from typing import Any, Dict, List

import httpx


class UsptoPedsService:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or "https://ped.uspto.gov/api/queries"

    async def search(self, query: str, max_results: int = 8) -> List[Dict[str, Any]]:
        payload = {
            "searchText": query,
            "df": "patentTitle",
            "facet": True,
            "fl": "*",
            "qf": "patentTitle patentAbstract appEarlyPubNumber patentNumber",
            "sort": "applId asc",
            "start": "0",
            "rows": str(max_results),
        }
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(self.base_url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        response = (
            data.get("queryResults", {})
            .get("searchResponse", {})
            .get("response", {})
        )
        docs = response.get("docs", []) or []
        results: List[Dict[str, Any]] = []
        for doc in docs:
            title = doc.get("patentTitle") or doc.get("appTitle") or ""
            number = doc.get("patentNumber") or doc.get("appEarlyPubNumber") or ""
            date = doc.get("patentIssueDate") or doc.get("appDate") or ""
            abstract = doc.get("patentAbstract") or doc.get("abstractText") or ""
            url = ""
            if number:
                url = f"https://patents.google.com/patent/{number}"
            if not url:
                continue
            content_bits = []
            if date:
                content_bits.append(f"date: {date}")
            if abstract:
                content_bits.append(abstract)
            content = " | ".join(content_bits)
            results.append(
                {
                    "url": url,
                    "title": title or number or url,
                    "content": content,
                    "score": None,
                }
            )
        return results
