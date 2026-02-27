from __future__ import annotations

import os
import re
import time
from typing import Any, Dict, List, Optional

from app.services.search import SearchService
from app.services.crawl import CrawlService
from app.services.rerank import RerankService
from app.services.cache import SimpleTTLCache
from app.services.epo_ops_service import EpoOpsService
from app.services.patentsview_service import PatentsViewService
from app.services.uspto_peds_service import UsptoPedsService

PATENT_NO_RE = re.compile(r"\b(?:US|WO|EP|CN|JP|KR|DE)?\d{6,}\b", re.IGNORECASE)
DATE_RE = re.compile(r"\b(20\d{2}[/-]\d{1,2}[/-]\d{1,2})\b")


def _extract_patent_fields(doc: Dict[str, Any]) -> Dict[str, Any]:
    title = doc.get("title") or ""
    url = doc.get("url") or ""
    content = doc.get("content") or ""
    number_match = PATENT_NO_RE.search(content) or PATENT_NO_RE.search(title)
    date_match = DATE_RE.search(content)
    return {
        "title": title or url,
        "number": number_match.group(0) if number_match else "",
        "date": date_match.group(1) if date_match else "",
        "link": url,
        "summary": (content[:300] or "").replace("\n", " "),
    }


def _flag_enabled(name: str, default: str = "true") -> bool:
    return os.environ.get(name, default).lower() == "true"


def _dedupe_sources(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    deduped: List[Dict[str, Any]] = []
    for item in items:
        url = (item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(item)
    return deduped


async def _collect_patent_sources(
    query: str,
    cache_prefix: str,
    search_svc: Optional[SearchService],
    patentsview_svc: Optional[PatentsViewService],
    epo_ops_svc: Optional[EpoOpsService],
    uspto_svc: Optional[UsptoPedsService],
    cache: Optional[SimpleTTLCache],
    max_results: int,
    providers_used: List[str],
    errors: List[str],
) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    if patentsview_svc:
        cache_key = f"{cache_prefix}:patentsview:{query}"
        cached = cache.get(cache_key) if cache else None
        if cached:
            sources.extend(cached)
            providers_used.append("patentsview:cache")
        else:
            try:
                pv_sources = await patentsview_svc.search(query, max_results=max_results)
                if pv_sources:
                    sources.extend(pv_sources)
                providers_used.append("patentsview")
                if cache and pv_sources:
                    cache.set(cache_key, pv_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))

    if epo_ops_svc:
        cache_key = f"{cache_prefix}:epo_ops:{query}"
        cached = cache.get(cache_key) if cache else None
        if cached:
            sources.extend(cached)
            providers_used.append("epo_ops:cache")
        else:
            try:
                epo_sources = await epo_ops_svc.search(query, max_results=max_results)
                if epo_sources:
                    sources.extend(epo_sources)
                providers_used.append("epo_ops")
                if cache and epo_sources:
                    cache.set(cache_key, epo_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))

    if uspto_svc:
        cache_key = f"{cache_prefix}:uspto:{query}"
        cached = cache.get(cache_key) if cache else None
        if cached:
            sources.extend(cached)
            providers_used.append("uspto:cache")
        else:
            try:
                uspto_sources = await uspto_svc.search(query, max_results=max_results)
                if uspto_sources:
                    sources.extend(uspto_sources)
                providers_used.append("uspto")
                if cache and uspto_sources:
                    cache.set(cache_key, uspto_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))

    sources = _dedupe_sources(sources)
    if search_svc and len(sources) < max_results:
        cache_key_search = f"{cache_prefix}:search:{query}"
        cached = cache.get(cache_key_search) if cache else None
        if cached:
            sources.extend(cached)
            providers_used.append("search:cache")
        else:
            try:
                take = max_results - len(sources)
                search_sources, provider_name = await search_svc.search(query, max_results=take)
                if search_sources:
                    sources.extend(search_sources)
                providers_used.append(f"search:{provider_name}")
                if cache and search_sources:
                    cache.set(cache_key_search, search_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
    return _dedupe_sources(sources)[:max_results]


async def _summarize_patents(
    query: str, sources: List[Dict[str, Any]], llm_client: Optional[Dict[str, Any]]
) -> str:
    if not llm_client:
        return "未配置 LLM，无法生成专利综合摘要。"
    messages = [
        {
            "role": "system",
            "content": "你是专利检索与分析助手。基于来源总结专利要点与可能的创新方向，必须带编号引用 [1], [2]...。",
        },
        {
            "role": "user",
            "content": f"检索主题: {query}\n\n来源：\n"
            + "\n".join(
                f"[{idx+1}] {src.get('title') or src.get('url')}: {src.get('content','')[:400]}"
                for idx, src in enumerate(sources)
            ),
        },
    ]
    completion = await llm_client["completion"](messages=messages, temperature=0.3)
    return completion["choices"][0]["message"]["content"] if completion else ""


async def run_patent_search(query: str, app_state: Any) -> Dict[str, Any]:
    t0 = time.perf_counter()
    providers = getattr(app_state, "providers", None)
    llm_client = getattr(app_state, "llm", None)
    cache: Optional[SimpleTTLCache] = getattr(app_state, "cache", None)

    search_svc = SearchService(providers) if providers else None
    patentsview_base_url = os.environ.get("PATENTSVIEW_BASE_URL") or "https://api.patentsview.org/patents/query"
    patentsview_svc = (
        PatentsViewService(base_url=patentsview_base_url)
        if _flag_enabled("FEATURE_PATENTS_PATENTSVIEW")
        else None
    )
    epo_ops_svc = EpoOpsService() if _flag_enabled("FEATURE_PATENTS_EPO_OPS", "false") else None
    uspto_base_url = os.environ.get("USPTO_PEDS_BASE_URL")
    uspto_svc = (
        UsptoPedsService(base_url=uspto_base_url)
        if _flag_enabled("FEATURE_PATENTS_USPTO", "false")
        else None
    )
    crawl_svc = CrawlService()
    rerank_svc = RerankService()

    sources: List[Dict[str, Any]] = []
    errors: List[str] = []
    providers_used: List[str] = []
    model_name = llm_client.get("model") if llm_client else None

    sources = await _collect_patent_sources(
        query=query,
        cache_prefix="patents:search",
        search_svc=search_svc,
        patentsview_svc=patentsview_svc,
        epo_ops_svc=epo_ops_svc,
        uspto_svc=uspto_svc,
        cache=cache,
        max_results=8,
        providers_used=providers_used,
        errors=errors,
    )

    if not sources:
        return {
            "result": "暂无可用来源，检查搜索或 API Key 配置。",
            "sources": [],
            "patents": [],
            "stats": {"latency_ms": int((time.perf_counter() - t0) * 1000)},
            "errors": errors,
            "meta": {"model": model_name, "providers": providers_used},
        }

    urls = [s.get("url") for s in sources if s.get("url")]
    crawled: List[Dict[str, Any]] = []
    to_crawl: List[str] = []
    for url in urls:
        cache_key_crawl = f"patents:crawl:{url}"
        cached_doc = cache.get(cache_key_crawl) if cache else None
        if cached_doc:
            crawled.append(cached_doc)
            continue
        to_crawl.append(url)

    if to_crawl:
        fetched = await crawl_svc.batch_extract(to_crawl, limit=4)
        for doc in fetched:
            if not doc:
                continue
            crawled.append(doc)
            if cache:
                cache.set(f"patents:crawl:{doc.get('url')}", doc)
        if fetched:
            providers_used.append("crawl:httpx+trafilatura")

    merged_sources: List[Dict[str, Any]] = []
    for s in sources:
        url = s.get("url")
        match = next((c for c in crawled if c.get("url") == url), None)
        if match and match.get("content"):
            s = {**s, "content": match.get("content"), "title": s.get("title") or match.get("title")}
        merged_sources.append(s)

    reranked = rerank_svc.rerank(query, merged_sources, top_k=6)
    providers_used.append("rerank:bm25")

    try:
        overview = await _summarize_patents(query, reranked, llm_client)
        if model_name:
            providers_used.append(f"llm:{model_name}")
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc))
        overview = "LLM 调用失败，返回基础检索结果。"
    patents = [_extract_patent_fields(doc) for doc in reranked]

    latency_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "result": overview,
        "patents": patents,
        "sources": reranked,
        "stats": {"latency_ms": latency_ms},
        "errors": errors,
        "meta": {"model": model_name, "providers": providers_used},
    }


async def run_patent_evaluate(idea: str, app_state: Any) -> Dict[str, Any]:
    t0 = time.perf_counter()
    providers = getattr(app_state, "providers", None)
    llm_client = getattr(app_state, "llm", None)
    cache: Optional[SimpleTTLCache] = getattr(app_state, "cache", None)
    search_svc = SearchService(providers) if providers else None
    patentsview_base_url = os.environ.get("PATENTSVIEW_BASE_URL") or "https://api.patentsview.org/patents/query"
    patentsview_svc = (
        PatentsViewService(base_url=patentsview_base_url)
        if _flag_enabled("FEATURE_PATENTS_PATENTSVIEW")
        else None
    )
    epo_ops_svc = EpoOpsService() if _flag_enabled("FEATURE_PATENTS_EPO_OPS", "false") else None
    uspto_base_url = os.environ.get("USPTO_PEDS_BASE_URL")
    uspto_svc = (
        UsptoPedsService(base_url=uspto_base_url)
        if _flag_enabled("FEATURE_PATENTS_USPTO", "false")
        else None
    )
    crawl_svc = CrawlService()
    rerank_svc = RerankService()

    sources: List[Dict[str, Any]] = []
    errors: List[str] = []
    providers_used: List[str] = []
    model_name = llm_client.get("model") if llm_client else None

    sources = await _collect_patent_sources(
        query=idea,
        cache_prefix="patents:evaluate",
        search_svc=search_svc,
        patentsview_svc=patentsview_svc,
        epo_ops_svc=epo_ops_svc,
        uspto_svc=uspto_svc,
        cache=cache,
        max_results=8,
        providers_used=providers_used,
        errors=errors,
    )

    if not sources:
        return {
            "analysis": "暂无可用来源，检查搜索或 API Key 配置。",
            "sources": [],
            "stats": {"latency_ms": int((time.perf_counter() - t0) * 1000)},
            "errors": errors,
            "meta": {"model": model_name, "providers": providers_used},
        }

    urls = [s.get("url") for s in sources if s.get("url")]
    crawled: List[Dict[str, Any]] = []
    to_crawl: List[str] = []
    for url in urls:
        cache_key_crawl = f"patents:evaluate:crawl:{url}"
        cached_doc = cache.get(cache_key_crawl) if cache else None
        if cached_doc:
            crawled.append(cached_doc)
            continue
        to_crawl.append(url)

    if to_crawl:
        fetched = await crawl_svc.batch_extract(to_crawl, limit=4)
        for doc in fetched:
            if not doc:
                continue
            crawled.append(doc)
            if cache:
                cache.set(f"patents:evaluate:crawl:{doc.get('url')}", doc)
        if fetched:
            providers_used.append("crawl:httpx+trafilatura")

    merged_sources: List[Dict[str, Any]] = []
    for s in sources:
        url = s.get("url")
        match = next((c for c in crawled if c.get("url") == url), None)
        if match and match.get("content"):
            s = {**s, "content": match.get("content"), "title": s.get("title") or match.get("title")}
        merged_sources.append(s)

    reranked = rerank_svc.rerank(idea, merged_sources, top_k=6)
    providers_used.append("rerank:bm25")

    if llm_client:
        messages = [
            {
                "role": "system",
                "content": "你是专利相似性分析助手。基于来源给出重叠点、可能风险与差异点，必须带编号引用 [1], [2]...。",
            },
            {
                "role": "user",
                "content": f"想法: {idea}\n\n来源：\n"
                + "\n".join(
                    f"[{idx+1}] {src.get('title') or src.get('url')}: {src.get('content','')[:400]}"
                    for idx, src in enumerate(reranked)
                ),
            },
        ]
        try:
            completion = await llm_client["completion"](messages=messages, temperature=0.3)
            analysis = completion["choices"][0]["message"]["content"] if completion else ""
            if model_name:
                providers_used.append(f"llm:{model_name}")
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
            analysis = "LLM 调用失败，返回基础检索结果。"
    else:
        analysis = "未配置 LLM，无法生成相似性分析。"

    latency_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "analysis": analysis,
        "sources": reranked,
        "stats": {"latency_ms": latency_ms},
        "errors": errors,
        "meta": {"model": model_name, "providers": providers_used},
    }
