from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional, Tuple

from app.graphs.roadmap import build_roadmap_graph
from app.services.search import SearchService
from app.services.crawl import CrawlService
from app.services.rerank import RerankService
from app.services.cache import SimpleTTLCache


def _strip_code_fence(text: str) -> str:
    if text.strip().startswith("```"):
        parts = text.strip().split("```")
        if len(parts) >= 3:
            return parts[1].strip()
    return text.strip()


def _format_markdown(outline: Dict[str, Any]) -> str:
    lines = ["# Technology Roadmap"]
    phases = outline.get("phases") or []
    if phases:
        lines.append("## Phases")
        for idx, p in enumerate(phases, 1):
            title = p.get("title") or f"Phase {idx}"
            detail = p.get("detail") or ""
            lines.append(f"- {title}：{detail}")
    tasks = outline.get("tasks") or []
    if tasks:
        lines.append("## Key Tasks")
        for idx, t in enumerate(tasks, 1):
            title = t.get("title") or f"Task {idx}"
            detail = t.get("detail") or ""
            lines.append(f"- {title}：{detail}")
    milestones = outline.get("milestones") or []
    if milestones:
        lines.append("## Milestones")
        for idx, m in enumerate(milestones, 1):
            title = m.get("title") or f"Milestone {idx}"
            detail = m.get("detail") or ""
            lines.append(f"- {title}：{detail}")
    return "\n".join(lines)


def _flag_enabled(name: str, default: str = "true") -> bool:
    return os.environ.get(name, default).lower() == "true"


async def run_roadmap_pipeline(idea: str, app_state: Any) -> Dict[str, Any]:
    t0 = time.perf_counter()
    providers = getattr(app_state, "providers", None)
    llm_client = getattr(app_state, "llm", None)
    cache: Optional[SimpleTTLCache] = getattr(app_state, "cache", None)

    search_svc = SearchService(providers) if providers else None
    crawl_svc = CrawlService()
    rerank_svc = RerankService()

    sources: List[Dict[str, Any]] = []
    errors: List[str] = []
    providers_used: List[str] = []
    model_name = llm_client.get("model") if llm_client else None
    progress: List[str] = []

    if _flag_enabled("FEATURE_ROADMAP_LANGGRAPH", "true"):

        async def search_node(state: Dict[str, Any]) -> Dict[str, Any]:
            cache_key_search = f"roadmap:search:{idea}"
            sources_local: List[Dict[str, Any]] = []
            cache_local: Optional[SimpleTTLCache] = state.get("cache")
            search_local: Optional[SearchService] = state.get("search_svc")
            if cache_local:
                cached_sources = cache_local.get(cache_key_search)
                if cached_sources:
                    sources_local = cached_sources
                    state["providers_used"].append("search:cache")
            if not sources_local and search_local:
                try:
                    sources_local, provider_name = await search_local.search(idea, max_results=6)
                    state["providers_used"].append(f"search:{provider_name}")
                    if cache_local and sources_local:
                        cache_local.set(cache_key_search, sources_local)
                except Exception as exc:  # noqa: BLE001
                    state["errors"].append(str(exc))
            if not sources_local and not search_local:
                state["errors"].append("search service not configured")
            state["progress"].append("search_done")
            state["sources"] = sources_local
            return state

        async def crawl_node(state: Dict[str, Any]) -> Dict[str, Any]:
            sources_local = state.get("sources") or []
            cache_local: Optional[SimpleTTLCache] = state.get("cache")
            crawl_local: CrawlService = state["crawl_svc"]
            if not sources_local:
                state["progress"].append("crawl_done")
                return state
            urls = [s.get("url") for s in sources_local if s.get("url")]
            crawled: List[Dict[str, Any]] = []
            to_crawl: List[str] = []
            for url in urls:
                cache_key_crawl = f"roadmap:crawl:{url}"
                cached_doc = cache_local.get(cache_key_crawl) if cache_local else None
                if cached_doc:
                    crawled.append(cached_doc)
                    continue
                to_crawl.append(url)
            if to_crawl:
                fetched = await crawl_local.batch_extract(to_crawl, limit=4)
                for doc in fetched:
                    if not doc:
                        continue
                    crawled.append(doc)
                    if cache_local:
                        cache_local.set(f"roadmap:crawl:{doc.get('url')}", doc)
                if fetched:
                    state["providers_used"].append("crawl:httpx+trafilatura")
            merged_sources: List[Dict[str, Any]] = []
            for s in sources_local:
                url = s.get("url")
                match = next((c for c in crawled if c.get("url") == url), None)
                if match and match.get("content"):
                    s = {**s, "content": match.get("content"), "title": s.get("title") or match.get("title")}
                merged_sources.append(s)
            state["merged_sources"] = merged_sources
            state["progress"].append("crawl_done")
            return state

        async def synth_node(state: Dict[str, Any]) -> Dict[str, Any]:
            sources_local = state.get("merged_sources") or state.get("sources") or []
            if not sources_local:
                state["progress"].append("synth_done")
                latency_ms = int((time.perf_counter() - state["t0"]) * 1000)
                state["response"] = {
                    "result": {"markdown": "No sources available. Check search or API Key configuration.", "outline": {}},
                    "sources": [],
                    "stats": {"latency_ms": latency_ms},
                    "errors": state["errors"],
                    "meta": {"model": state["model_name"], "providers": state["providers_used"]},
                    "progress": state["progress"],
                }
                return state

            rerank_local: RerankService = state["rerank_svc"]
            reranked = rerank_local.rerank(idea, sources_local, top_k=6)
            state["providers_used"].append("rerank:bm25")

            raw = ""
            if state.get("llm_client"):
                messages = [
                    {
                        "role": "system",
                        "content": (
                            "你是技术路线规划助手。基于来源输出 JSON，字段包含 phases/tasks/milestones，"
                            "每个条目包含 title、detail，并在 detail 中标注引用 [1],[2]..."
                        ),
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
                    completion = await state["llm_client"]["completion"](messages=messages, temperature=0.3)
                    raw = completion["choices"][0]["message"]["content"] if completion else ""
                    if state["model_name"]:
                        state["providers_used"].append(f"llm:{state['model_name']}")
                except Exception as exc:  # noqa: BLE001
                    state["errors"].append(str(exc))
            else:
                state["errors"].append("LLM 未配置，输出精简提纲")

            outline: Dict[str, Any] = {}
            if raw:
                try:
                    outline = json.loads(_strip_code_fence(raw))
                except Exception:
                    outline = {}

            if outline:
                markdown = _format_markdown(outline)
            else:
                markdown = raw or "Failed to generate structured outline."

            state["progress"].append("synth_done")
            latency_ms = int((time.perf_counter() - state["t0"]) * 1000)
            state["response"] = {
                "result": {"markdown": markdown, "outline": outline},
                "sources": reranked,
                "stats": {"latency_ms": latency_ms},
                "errors": state["errors"],
                "meta": {"model": state["model_name"], "providers": state["providers_used"]},
                "progress": state["progress"],
            }
            return state

        graph = build_roadmap_graph(search_node, crawl_node, synth_node)
        initial_state: Dict[str, Any] = {
            "idea": idea,
            "search_svc": search_svc,
            "crawl_svc": crawl_svc,
            "rerank_svc": rerank_svc,
            "llm_client": llm_client,
            "cache": cache,
            "providers_used": providers_used,
            "errors": errors,
            "model_name": model_name,
            "progress": progress,
            "t0": t0,
        }
        final_state = await graph.ainvoke(initial_state)
        return final_state["response"]

    cache_key_search = f"roadmap:search:{idea}"
    if cache:
        cached_sources = cache.get(cache_key_search)
        if cached_sources:
            sources = cached_sources
            providers_used.append("search:cache")
    if not sources and search_svc:
        try:
            sources, provider_name = await search_svc.search(idea, max_results=6)
            providers_used.append(f"search:{provider_name}")
            if cache and sources:
                cache.set(cache_key_search, sources)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
    progress.append("search_done")

    if not sources:
        return {
            "result": {"markdown": "No sources available. Check search or API Key configuration.", "outline": {}},
            "sources": [],
            "stats": {"latency_ms": int((time.perf_counter() - t0) * 1000)},
            "errors": errors,
            "meta": {"model": model_name, "providers": providers_used},
            "progress": progress,
        }

    urls = [s.get("url") for s in sources if s.get("url")]
    crawled: List[Dict[str, Any]] = []
    to_crawl: List[str] = []
    for url in urls:
        cache_key_crawl = f"roadmap:crawl:{url}"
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
                cache.set(f"roadmap:crawl:{doc.get('url')}", doc)
        if fetched:
            providers_used.append("crawl:httpx+trafilatura")
    progress.append("crawl_done")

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
                "content": (
                    "你是技术路线规划助手。基于来源输出 JSON，字段包含 phases/tasks/milestones，"
                    "每个条目包含 title、detail，并在 detail 中标注引用 [1],[2]..."
                ),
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
            raw = completion["choices"][0]["message"]["content"] if completion else ""
            if model_name:
                providers_used.append(f"llm:{model_name}")
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
            raw = ""
    else:
        raw = ""
        errors.append("LLM not configured. Outputting simplified outline.")

    outline: Dict[str, Any] = {}
    if raw:
        try:
            outline = json.loads(_strip_code_fence(raw))
        except Exception:
            outline = {}

    if outline:
        markdown = _format_markdown(outline)
    else:
        markdown = raw or "Failed to generate structured outline."

    progress.append("synth_done")
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "result": {"markdown": markdown, "outline": outline},
        "sources": reranked,
        "stats": {"latency_ms": latency_ms},
        "errors": errors,
        "meta": {"model": model_name, "providers": providers_used},
        "progress": progress,
    }
