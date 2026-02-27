from __future__ import annotations

from typing import Any, Dict, List, Optional

LITERATURE_SOURCE_CATALOG: List[Dict[str, Any]] = [
    {
        "name": "openalex",
        "label": "OpenAlex",
        "kind": "api",
        "domain": "",
        "crawl_allowed": True,
        "search_allowed": False,
        "lang": "en",
    },
    {
        "name": "semanticscholar",
        "label": "Semantic Scholar",
        "kind": "api",
        "domain": "",
        "crawl_allowed": True,
        "search_allowed": False,
        "lang": "en",
    },
    {
        "name": "arxiv",
        "label": "arXiv",
        "kind": "api",
        "domain": "arxiv.org",
        "crawl_allowed": True,
        "search_allowed": False,
        "lang": "en",
    },
    {
        "name": "scholar",
        "label": "Google Scholar",
        "kind": "search",
        "domain": "scholar.google.com",
        "crawl_allowed": False,
        "search_allowed": True,
        "lang": "en",
    },
    {
        "name": "wos",
        "label": "Web of Science",
        "kind": "search",
        "domain": "webofscience.com",
        "crawl_allowed": False,
        "search_allowed": True,
        "lang": "en",
    },
    {
        "name": "cnki",
        "label": "CNKI",
        "kind": "search",
        "domain": "cnki.net",
        "crawl_allowed": False,
        "search_allowed": True,
        "lang": "zh",
    },
    {
        "name": "wanfang",
        "label": "Wanfang",
        "kind": "search",
        "domain": "wanfangdata.com.cn",
        "crawl_allowed": False,
        "search_allowed": True,
        "lang": "zh",
    },
    {
        "name": "cqvip",
        "label": "CQVIP",
        "kind": "search",
        "domain": "cqvip.com",
        "crawl_allowed": False,
        "search_allowed": True,
        "lang": "zh",
    },
    {
        "name": "zhihu",
        "label": "Zhihu",
        "kind": "search",
        "domain": "zhihu.com",
        "crawl_allowed": True,
        "search_allowed": True,
        "lang": "zh",
    },
]

DEFAULT_LITERATURE_SOURCES = ["openalex", "semanticscholar", "arxiv"]


def resolve_literature_sources(selected: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    names = {s for s in (selected or []) if s}
    if not names:
        names = set(DEFAULT_LITERATURE_SOURCES)
    return [dict(src) for src in LITERATURE_SOURCE_CATALOG if src["name"] in names]


def get_unknown_sources(selected: Optional[List[str]] = None) -> List[str]:
    if not selected:
        return []
    known = {src["name"] for src in LITERATURE_SOURCE_CATALOG}
    return [s for s in selected if s and s not in known]


def build_search_domains(sources: List[Dict[str, Any]]) -> List[str]:
    return [s["domain"] for s in sources if s.get("search_allowed") and s.get("domain")]


def build_crawl_blocklist(sources: List[Dict[str, Any]]) -> List[str]:
    return [s["domain"] for s in sources if not s.get("crawl_allowed") and s.get("domain")]


def partition_search_domains(sources: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    buckets: Dict[str, List[str]] = {}
    for src in sources:
        if not src.get("search_allowed"):
            continue
        domain = src.get("domain")
        lang = src.get("lang") or "en"
        if not domain:
            continue
        buckets.setdefault(lang, []).append(domain)
    return buckets


def get_source_langs(sources: List[Dict[str, Any]]) -> List[str]:
    langs = []
    for src in sources:
        lang = src.get("lang")
        if lang and lang not in langs:
            langs.append(lang)
    return langs
