from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx

from app.provider_registry import ProviderRegistry, SearchProvider


class SearchService:
    def __init__(self, providers: ProviderRegistry):
        self.providers = providers

    async def search(
        self,
        query: str,
        max_results: int = 6,
        include_domains: Optional[List[str]] = None,
    ) -> tuple[List[Dict[str, Any]], str]:
        # 目前支持 Tavily；若不可用则返回空列表
        tavily = self.providers.search.get("tavily") if self.providers else None
        if not tavily or not tavily.enabled or not tavily.api_key:
            return [], "none"
        results = await self._tavily_search(tavily, query, max_results, include_domains)
        return results, "tavily"

    async def _tavily_search(
        self,
        provider: SearchProvider,
        query: str,
        max_results: int,
        include_domains: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        url = provider.base_url or "https://api.tavily.com/search"
        payload = {
            "api_key": provider.api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
            "include_answer": False,
            "include_images": False,
            "include_domains": include_domains or [],
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        results = data.get("results", []) or []
        normalized: List[Dict[str, Any]] = []
        for r in results:
            normalized.append(
                {
                    "url": r.get("url"),
                    "title": r.get("title"),
                    "content": r.get("content"),
                    "score": r.get("score"),
                }
            )
        return normalized
