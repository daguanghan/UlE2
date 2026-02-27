from __future__ import annotations

from typing import Any, Dict, List
import xml.etree.ElementTree as ET

import httpx


class ArxivService:
    def __init__(self, base_url: str = "https://export.arxiv.org/api/query"):
        self.base_url = base_url

    async def search(self, query: str, max_results: int = 6) -> List[Dict[str, Any]]:
        params = {"search_query": f"all:{query}", "start": 0, "max_results": max_results}
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(self.base_url, params=params)
            resp.raise_for_status()
            xml_text = resp.text
        return _parse_arxiv_feed(xml_text)


def _parse_arxiv_feed(xml_text: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return results
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    ns_arxiv = {"arxiv": "http://arxiv.org/schemas/atom"}
    for entry in root.findall("atom:entry", ns):
        title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
        published = (entry.findtext("atom:published", default="", namespaces=ns) or "").strip()
        year = None
        if published[:4].isdigit():
            year = int(published[:4])
        venue = "arXiv"
        primary = entry.find("arxiv:primary_category", ns_arxiv)
        if primary is not None and primary.attrib.get("term"):
            venue = f"arXiv:{primary.attrib.get('term')}"
        url = ""
        for link in entry.findall("atom:link", ns):
            rel = link.attrib.get("rel")
            href = link.attrib.get("href")
            if rel == "alternate" and href:
                url = href
                break
        if not url:
            continue
        results.append(
            {
                "url": url,
                "title": title or url,
                "content": summary,
                "score": None,
                "year": year,
                "venue": venue,
            }
        )
    return results
