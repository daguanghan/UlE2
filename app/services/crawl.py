from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, Optional

import httpx
import trafilatura


class CrawlService:
    def __init__(self, timeout: int = 20):
        self.timeout = timeout

    async def fetch(self, url: str) -> Optional[str]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url, follow_redirects=True)
                resp.raise_for_status()
                return resp.text
        except Exception:
            return None

    async def extract(self, url: str) -> Dict[str, Any]:
        html = await self.fetch(url)
        if not html:
            return {"url": url, "content": "", "title": ""}
        text = trafilatura.extract(html, url=url, include_comments=False, include_tables=False) or ""
        title = _extract_title(html, url)
        return {"url": url, "content": text, "title": title}

    async def batch_extract(self, urls: list[str], limit: int = 4) -> list[Dict[str, Any]]:
        urls = urls[:limit]
        results: list[Dict[str, Any]] = []
        sem = asyncio.Semaphore(4)

        async def worker(u: str):
            async with sem:
                results.append(await self.extract(u))

        await asyncio.gather(*(worker(u) for u in urls))
        return results


def _extract_title(html: str, url: str) -> str:
    try:
        meta = trafilatura.extract_metadata(html, url=url)
        if meta and getattr(meta, "title", None):
            return meta.title
    except Exception:
        pass
    match = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""
