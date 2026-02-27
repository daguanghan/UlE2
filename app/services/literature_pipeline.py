from __future__ import annotations

import asyncio
import json
import hashlib
import os
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.services.search import SearchService
from app.services.summarize import SummarizeService
from app.services.crawl import CrawlService
from app.services.rerank import RerankService
from app.services.cache import SimpleTTLCache
from app.services.openalex_service import OpenAlexService
from app.services.semantic_scholar_service import SemanticScholarService
from app.services.arxiv_service import ArxivService
from app.services.crossref_service import CrossrefService
from app.services.literature_sources import (
    build_crawl_blocklist,
    build_search_domains,
    get_source_langs,
    get_unknown_sources,
    partition_search_domains,
    resolve_literature_sources,
)
from app.services.unpaywall_service import UnpaywallService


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


def _normalize_mode(mode: str) -> str:
    mode_key = (mode or "both").strip().lower()
    if mode_key not in {"search", "crawl", "both"}:
        return "both"
    return mode_key


def _domain_blocked(url: str, blocked: List[str]) -> bool:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    for domain in blocked:
        if host == domain or host.endswith(f".{domain}"):
            return True
    return False


def _normalize_domain(domain: str) -> str:
    if not domain:
        return ""
    value = domain.strip().lower()
    if value.startswith("http"):
        value = urlparse(value).netloc
    if value.startswith("www."):
        value = value[4:]
    return value


def _normalize_custom_sites(raw_sites: Optional[List[str]]) -> Dict[str, List[str]]:
    urls: List[str] = []
    domains: List[str] = []
    for item in raw_sites or []:
        value = (item or "").strip()
        if not value:
            continue
        if not value.startswith("http"):
            value = f"https://{value}"
        parsed = urlparse(value)
        if not parsed.netloc:
            continue
        urls.append(value)
        domain = _normalize_domain(parsed.netloc)
        if domain and domain not in domains:
            domains.append(domain)
    return {"urls": urls, "domains": domains}


def _contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _looks_like_dead_link(url: str) -> bool:
    return bool(re.search(r"/(404|not-found|notfound|page-not-found|error)(/|\\.|$)", url or "", re.IGNORECASE))


def _detect_lang(text: str) -> str:
    return "zh" if _contains_cjk(text) else "en"


def _infer_year(text: str) -> Optional[int]:
    match = re.search(r"\b(20\d{2})\b", text or "")
    if not match:
        return None
    try:
        return int(match.group(1))
    except Exception:
        return None


async def _translate_text(llm_client: Optional[Dict[str, Any]], text: str, target_lang: str) -> Optional[str]:
    if not llm_client or not text.strip():
        return None
    lang_label = "中文" if target_lang == "zh" else "英文"
    messages = [
        {"role": "system", "content": f"将用户输入翻译为{lang_label}，只输出翻译结果，不要添加解释。"},
        {"role": "user", "content": text},
    ]
    completion = await llm_client["completion"](messages=messages, temperature=0)
    translated = completion["choices"][0]["message"]["content"] if completion else ""
    return translated.strip() or None


async def _expand_query_variants(
    llm_client: Optional[Dict[str, Any]],
    text: str,
    lang: str,
    fuzzy: bool,
) -> List[str]:
    if not text:
        return []
    if not fuzzy or not llm_client:
        return [text]
    lang_label = "中文" if lang == "zh" else "英文"
    messages = [
        {
            "role": "system",
            "content": (
                f"你是检索助手。基于输入生成 3-4 个{lang_label}检索关键词变体，"
                "输出 JSON 数组，元素为字符串，不要解释。"
            ),
        },
        {"role": "user", "content": text},
    ]
    completion = await llm_client["completion"](messages=messages, temperature=0.2)
    raw = completion["choices"][0]["message"]["content"] if completion else ""
    variants: List[str] = []
    if raw:
        try:
            data = json.loads(raw)  # type: ignore[name-defined]
            if isinstance(data, list):
                variants = [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            variants = []
    if text not in variants:
        variants.insert(0, text)
    return variants[:4]


def _build_search_query(variants: List[str]) -> str:
    if not variants:
        return ""
    if len(variants) == 1:
        return variants[0]
    terms = []
    for v in variants:
        cleaned = " ".join(v.split()).strip()
        if not cleaned:
            continue
        if " " in cleaned:
            terms.append(f"\"{cleaned}\"")
        else:
            terms.append(cleaned)
    return " OR ".join(terms) or variants[0]


def _normalize_size(size: str) -> int:
    cap = int(os.environ.get("LITERATURE_MAX_RESULTS_CAP", "200"))
    raw = (size or "").strip().lower()
    if raw.isdigit():
        value = int(raw)
    else:
        mapping = {
            "10": 10,
            "25": 25,
            "unlimited": 100,
            "all": 100,
            "small": 10,
            "large": 100,
        }
        value = mapping.get(raw, 10)
    return max(6, min(cap, value))


def _cache_key(prefix: str, text: str) -> str:
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    return f"{prefix}:{digest}"


async def run_literature_pipeline(
    query: str,
    app_state: Any,
    mode: str = "both",
    selected_sources: Optional[List[str]] = None,
    fuzzy: bool = True,
    auto_translate: bool = True,
    size: str = "20",
    custom_sites: Optional[List[str]] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    providers = getattr(app_state, "providers", None)
    llm_client = getattr(app_state, "llm", None)
    cache: Optional[SimpleTTLCache] = getattr(app_state, "cache", None)

    mode_key = _normalize_mode(mode)
    target_results = _normalize_size(size)
    selected = resolve_literature_sources(selected_sources)
    custom_info = _normalize_custom_sites(custom_sites)
    custom_domains = custom_info["domains"]
    custom_urls = custom_info["urls"]
    selected_names = {s.get("name") for s in selected}
    unknown = get_unknown_sources(selected_sources)
    if unknown:
        errors = [f"未知来源: {', '.join(unknown)}"]
    else:
        errors = []
    crawl_blocklist = build_crawl_blocklist(selected)
    search_domains = build_search_domains(selected)
    if custom_domains:
        search_domains = list(dict.fromkeys(search_domains + custom_domains))
    search_domains_by_lang = partition_search_domains(selected)
    if custom_domains:
        custom_en: List[str] = []
        custom_zh: List[str] = []
        for domain in custom_domains:
            if domain.endswith(".cn") or any(tag in domain for tag in ["cnki", "wanfang", "cqvip", "zhihu"]):
                custom_zh.append(domain)
            else:
                custom_en.append(domain)
        if custom_en:
            search_domains_by_lang.setdefault("en", []).extend(custom_en)
        if custom_zh:
            search_domains_by_lang.setdefault("zh", []).extend(custom_zh)
    use_search = mode_key in {"search", "both"} or (mode_key == "crawl" and bool(search_domains))
    use_crawl = mode_key in {"crawl", "both"}
    if use_crawl and selected and not any(s.get("crawl_allowed") for s in selected):
        use_crawl = False
        errors.append("所选数据库不支持爬取，已切换为 SEARCH")

    search_svc = SearchService(providers) if providers else None
    openalex_svc = OpenAlexService() if _flag_enabled("FEATURE_LITERATURE_OPENALEX") else None
    semantic_svc = SemanticScholarService() if _flag_enabled("FEATURE_LITERATURE_SEMANTIC_SCHOLAR", "true") else None
    arxiv_svc = ArxivService() if _flag_enabled("FEATURE_LITERATURE_ARXIV", "true") else None
    crossref_svc = CrossrefService() if _flag_enabled("FEATURE_LITERATURE_CROSSREF", "true") else None
    unpaywall_svc = UnpaywallService() if _flag_enabled("FEATURE_LITERATURE_UNPAYWALL", "true") else None
    summarize_svc = SummarizeService(llm_client)
    crawl_svc = CrawlService()
    rerank_svc = RerankService()

    api_sources: List[Dict[str, Any]] = []
    search_sources: List[Dict[str, Any]] = []
    providers_used: List[str] = []
    model_name = llm_client.get("model") if llm_client else None
    query_lang = _detect_lang(query)
    selected_langs = get_source_langs(selected)
    need_zh = "zh" in selected_langs
    need_en = "en" in selected_langs
    query_zh = query if query_lang == "zh" else ""
    query_en = query if query_lang == "en" else ""
    if auto_translate and llm_client:
        if need_zh and not query_zh:
            query_zh = await _translate_text(llm_client, query, "zh") or query_zh
        if need_en and not query_en:
            query_en = await _translate_text(llm_client, query, "en") or query_en
    elif auto_translate and not llm_client:
        errors.append("LLM 未配置，无法自动翻译，已使用原始关键词。")
    if not query_zh:
        query_zh = query
    if not query_en:
        query_en = query

    if openalex_svc and "openalex" in selected_names:
        cache_key_openalex = f"literature:openalex:{query}"
        if cache:
            cached_sources = cache.get(cache_key_openalex)
        else:
            cached_sources = None
        if cached_sources:
            api_sources.extend(cached_sources)
            providers_used.append("openalex:cache")
        else:
            try:
                openalex_sources = await openalex_svc.search(query_en, max_results=target_results)
                if openalex_sources:
                    for item in openalex_sources:
                        item["source"] = "openalex"
                    api_sources.extend(openalex_sources)
                providers_used.append("openalex")
                if cache and openalex_sources:
                    cache.set(cache_key_openalex, openalex_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
    elif "openalex" in selected_names and not openalex_svc:
        errors.append("OpenAlex 未启用")

    if semantic_svc and "semanticscholar" in selected_names:
        cache_key_semantic = f"literature:semanticscholar:{query}"
        if cache:
            cached_sources = cache.get(cache_key_semantic)
        else:
            cached_sources = None
        if cached_sources:
            api_sources.extend(cached_sources)
            providers_used.append("semanticscholar:cache")
        else:
            try:
                semantic_sources = await semantic_svc.search(query_en, max_results=target_results)
                if semantic_sources:
                    for item in semantic_sources:
                        item["source"] = "semanticscholar"
                    api_sources.extend(semantic_sources)
                providers_used.append("semanticscholar")
                if cache and semantic_sources:
                    cache.set(cache_key_semantic, semantic_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
    elif "semanticscholar" in selected_names and not semantic_svc:
        errors.append("Semantic Scholar 未启用")

    if arxiv_svc and "arxiv" in selected_names:
        cache_key_arxiv = f"literature:arxiv:{query}"
        if cache:
            cached_sources = cache.get(cache_key_arxiv)
        else:
            cached_sources = None
        if cached_sources:
            api_sources.extend(cached_sources)
            providers_used.append("arxiv:cache")
        else:
            try:
                arxiv_sources = await arxiv_svc.search(query_en, max_results=target_results)
                if arxiv_sources:
                    for item in arxiv_sources:
                        item["source"] = "arxiv"
                    api_sources.extend(arxiv_sources)
                providers_used.append("arxiv")
                if cache and arxiv_sources:
                    cache.set(cache_key_arxiv, arxiv_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
    elif "arxiv" in selected_names and not arxiv_svc:
        errors.append("arXiv 未启用")

    api_sources = _dedupe_sources(api_sources)

    search_selected = [s for s in selected if s.get("search_allowed")]
    has_search_selected = bool(search_selected)

    if use_search and search_svc and search_domains and (has_search_selected or len(api_sources) < target_results or custom_domains):
        cache_key_search = f"literature:search:{query}:{','.join(search_domains)}"
        if cache:
            cached_sources = cache.get(cache_key_search)
        else:
            cached_sources = None
        if cached_sources:
            search_sources.extend(cached_sources)
            providers_used.append("search:cache")
        else:
            try:
                per_domain = max(2, 4)
                take_total = min(target_results, max(6, len(search_selected) * per_domain))
                if not has_search_selected:
                    take_total = min(target_results, max(6, target_results - len(api_sources)))
                domains_by_lang = {k: v for k, v in search_domains_by_lang.items() if v}
                if not domains_by_lang:
                    domains_by_lang = {"all": search_domains}
                lang_keys = list(domains_by_lang.keys())
                per_lang = max(2, take_total // max(1, len(lang_keys)))
                remaining = take_total
                all_search_sources: List[Dict[str, Any]] = []
                for idx, lang_key in enumerate(lang_keys):
                    if remaining <= 0:
                        break
                    domains = domains_by_lang[lang_key]
                    if lang_key == "zh":
                        base_query = query_zh
                        query_lang_key = "zh"
                    elif lang_key == "en":
                        base_query = query_en
                        query_lang_key = "en"
                    else:
                        base_query = query
                        query_lang_key = query_lang
                    variants = await _expand_query_variants(llm_client, base_query, query_lang_key, fuzzy)
                    search_query = _build_search_query(variants)
                    take = per_lang if idx < len(lang_keys) - 1 else remaining
                    search_sources, provider_name = await search_svc.search(
                        search_query,
                        max_results=take,
                        include_domains=domains or None,
                    )
                    for item in search_sources:
                        url = item.get("url") or ""
                        host = _normalize_domain(urlparse(url).netloc) if url else ""
                        item["source"] = host or f"search:{provider_name}"
                        if not item.get("venue") and host:
                            item["venue"] = host
                    providers_used.append(f"search:{provider_name}")
                    all_search_sources.extend(search_sources)
                    remaining -= take
                if all_search_sources:
                    search_sources.extend(all_search_sources)
                if cache and all_search_sources:
                    cache.set(cache_key_search, all_search_sources)
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
    elif use_search and not search_svc and not api_sources:
        errors.append("search service not configured")

    search_sources = [s for s in search_sources if not _looks_like_dead_link(s.get("url") or "")]
    search_sources = _dedupe_sources(search_sources)

    if has_search_selected:
        found_domains = {s.get("source") for s in search_sources if s.get("source")}
        for src in search_selected:
            domain = src.get("domain")
            if domain and domain not in found_domains:
                errors.append(f"{domain} 未返回结果")

    def _round_robin(groups: Dict[str, List[Dict[str, Any]]], limit: int) -> List[Dict[str, Any]]:
        ordered: List[Dict[str, Any]] = []
        keys = [k for k in groups.keys() if groups[k]]
        idx = 0
        while keys and len(ordered) < limit:
            key = keys[idx % len(keys)]
            bucket = groups.get(key, [])
            if bucket:
                ordered.append(bucket.pop(0))
            if not bucket:
                keys.remove(key)
                if not keys:
                    break
            idx += 1
        return ordered

    search_take = len(search_sources)
    if has_search_selected:
        search_take = min(len(search_sources), max(6, len(search_selected) * 3))
    search_groups: Dict[str, List[Dict[str, Any]]] = {}
    for item in search_sources:
        name = item.get("source") or "search"
        search_groups.setdefault(name, []).append(item)
    search_ordered = _round_robin(search_groups, search_take) if search_groups else []

    custom_sources: List[Dict[str, Any]] = []
    if custom_urls:
        for url in custom_urls:
            domain = _normalize_domain(urlparse(url).netloc)
            custom_sources.append(
                {
                    "url": url,
                    "title": domain or url,
                    "source": domain or "custom",
                    "venue": domain or "",
                }
            )
    combined_sources = _dedupe_sources(search_ordered + api_sources + custom_sources)
    if len(combined_sources) < target_results:
        combined_sources = _dedupe_sources(combined_sources + search_sources + api_sources)
    sources = combined_sources[:target_results]
    if custom_sources:
        sources = _dedupe_sources(sources + custom_sources)
    for item in sources:
        if not item.get("year"):
            item["year"] = _infer_year(item.get("content", "") or item.get("title", ""))

    if not sources:
        return {
            "result": "暂无可用来源，检查搜索或 API Key 配置。",
            "sources": [],
            "stats": {"latency_ms": int((time.perf_counter() - t0) * 1000)},
            "errors": errors,
            "meta": {"model": model_name, "providers": providers_used},
        }

    if unpaywall_svc and not unpaywall_svc.email:
        unpaywall_svc = None
        errors.append("UNPAYWALL_EMAIL 未配置，已跳过开放 PDF。")

    async def enrich_crossref(items: List[Dict[str, Any]]) -> bool:
        if not crossref_svc:
            return False
        targets: List[tuple[Dict[str, Any], str]] = []
        for item in items:
            if item.get("doi"):
                continue
            title = item.get("title") or ""
            if len(title) < 6:
                continue
            targets.append((item, title))
            if len(targets) >= 8:
                break
        if not targets:
            return False
        hit = False

        async def lookup(target: Dict[str, Any], title: str) -> None:
            nonlocal hit
            cache_key = _cache_key("literature:crossref", title)
            cached = cache.get(cache_key) if cache else None
            data = cached
            if not cached:
                try:
                    data = await crossref_svc.lookup_by_title(title)
                except Exception as exc:  # noqa: BLE001
                    errors.append(str(exc))
                    return
                if cache and data:
                    cache.set(cache_key, data)
            if not data:
                return
            hit = True
            doi = data.get("doi") or ""
            if doi and not target.get("doi"):
                target["doi"] = doi
                target["doi_url"] = f"https://doi.org/{doi}"
            if data.get("venue") and not target.get("venue"):
                target["venue"] = data["venue"]
            if data.get("year") and not target.get("year"):
                target["year"] = data["year"]

        await asyncio.gather(*(lookup(item, title) for item, title in targets))
        return hit

    async def enrich_unpaywall(items: List[Dict[str, Any]]) -> bool:
        if not unpaywall_svc:
            return False
        targets: List[tuple[Dict[str, Any], str]] = []
        for item in items:
            doi = item.get("doi") or ""
            if not doi:
                continue
            if item.get("oa_pdf_url") or item.get("oa_url"):
                continue
            targets.append((item, doi))
            if len(targets) >= 8:
                break
        if not targets:
            return False
        hit = False

        async def lookup(target: Dict[str, Any], doi: str) -> None:
            nonlocal hit
            key = f"literature:unpaywall:{doi.lower()}"
            cached = cache.get(key) if cache else None
            data = cached
            if not cached:
                try:
                    data = await unpaywall_svc.lookup(doi)
                except Exception as exc:  # noqa: BLE001
                    errors.append(str(exc))
                    return
                if cache and data:
                    cache.set(key, data)
            if not data:
                return
            hit = True
            if data.get("oa_pdf_url"):
                target["oa_pdf_url"] = data["oa_pdf_url"]
            if data.get("oa_url"):
                target["oa_url"] = data["oa_url"]
            if "is_oa" in data:
                target["is_oa"] = data["is_oa"]
            if data.get("license"):
                target["oa_license"] = data["license"]

        await asyncio.gather(*(lookup(item, doi) for item, doi in targets))
        return hit

    if await enrich_crossref(sources):
        providers_used.append("crossref")
    if await enrich_unpaywall(sources):
        providers_used.append("unpaywall")

    # 取前若干 URL 做爬取补充正文，再重排
    urls = [s.get("url") for s in sources if s.get("url")]
    crawled: List[Dict[str, Any]] = []
    to_crawl: List[str] = []

    if use_crawl:
        for url in urls:
            if crawl_blocklist and _domain_blocked(url, crawl_blocklist):
                continue
            cache_key_crawl = f"literature:crawl:{url}"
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
                cache.set(f"literature:crawl:{doc.get('url')}", doc)
        if fetched:
            providers_used.append("crawl:httpx+trafilatura")
    merged_sources: List[Dict[str, Any]] = []
    for s in sources:
        url = s.get("url")
        match = next((c for c in crawled if c.get("url") == url), None)
        if match and match.get("content"):
            s = {**s, "content": match.get("content"), "title": s.get("title") or match.get("title")}
        merged_sources.append(s)

    for item in merged_sources:
        if not item.get("year"):
            item["year"] = _infer_year(item.get("content", "") or item.get("title", ""))
    rerank_top_k = min(10, len(merged_sources))
    reranked = rerank_svc.rerank(query, merged_sources, top_k=rerank_top_k)
    all_sources_public: List[Dict[str, Any]] = []
    for item in merged_sources:
        trimmed = dict(item)
        if trimmed.get("content"):
            trimmed["content"] = trimmed["content"][:400]
        all_sources_public.append(trimmed)

    try:
        summary_lang = "zh" if query_lang == "zh" else "en"
        summary = await summarize_svc.summarize(
            query,
            reranked,
            options={
                "language": summary_lang,
                "min_zh_chars": 1500 if summary_lang == "zh" else 0,
                "min_en_words": 1000 if summary_lang == "en" else 0,
                "require_sections": True,
                "style": "麦肯锡式专业摘要",
            },
        )
        if model_name:
            providers_used.append(f"llm:{model_name}")
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc))
        summary = {"answer": "未配置 LLM，无法生成综合回答。"}
    providers_used.append("rerank:bm25")
    latency_ms = int((time.perf_counter() - t0) * 1000)

    return {
        "result": summary.get("answer", ""),
        "sources": reranked,
        "stats": {"latency_ms": latency_ms},
        "errors": errors,
        "meta": {
            "model": model_name,
            "providers": providers_used,
            "query_lang": query_lang,
            "query_en": query_en,
            "query_zh": query_zh,
            "fuzzy": fuzzy,
            "auto_translate": auto_translate,
            "size": target_results,
            "custom_sites": custom_domains,
            "all_sources": all_sources_public,
        },
    }
