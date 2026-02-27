from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

try:
    import feedparser
except Exception:  # pragma: no cover
    feedparser = None

try:
    from rapidfuzz import fuzz
except Exception:  # pragma: no cover
    fuzz = None

try:
    from crawl4ai import CacheMode, CrawlerRunConfig
except Exception:  # pragma: no cover
    CacheMode = None  # type: ignore
    CrawlerRunConfig = None  # type: ignore

from app.services.crawl import CrawlService
from app.services.search import SearchService
from app.services.jobs_sources import (
    DEFAULT_LISTING_SOURCES,
    SOURCE_REGION_MAP,
    build_keyword_sources,
    filter_sources_by_name,
    filter_sources_by_region,
    get_region_defaults,
    normalize_source_name,
    normalize_source_list,
)

DEFAULT_REFRESH_INTERVAL_SECONDS = 6 * 3600
DEFAULT_SEARCH_MAX_RESULTS = int(os.getenv("JOBS_SEARCH_MAX_RESULTS", "20"))
DEFAULT_SEARCH_SEED_LIMIT = int(os.getenv("JOBS_SEARCH_SEED_LIMIT", "6"))
DEFAULT_SEARCH_EXPAND_MAX_ITEMS = int(os.getenv("JOBS_SEARCH_EXPAND_MAX_ITEMS", "120"))
DEFAULT_PAGINATION_PAGES = int(os.getenv("JOBS_PAGINATION_PAGES", "5"))
DEFAULT_DETAIL_FETCH_LIMIT = int(os.getenv("JOBS_DETAIL_FETCH_LIMIT", "30"))
DEFAULT_MAX_LINKS_PER_PAGE = int(os.getenv("JOBS_MAX_LINKS_PER_PAGE", "150"))

JOB_LEVELS = {
    "phd": ["phd", "doctoral", "doctorate", "博士"],
    "postdoc": ["postdoc", "post-doctoral", "postdoctoral", "博士后"],
    "lecturer": ["lecturer", "assistant professor", "assistant prof", "讲师", "助理教授"],
    "associate": ["associate professor", "senior lecturer", "副教授", "高级讲师"],
    "professor": ["professor", "chair", "full professor", "教授"],
}

REGION_BLOCKLIST = {
    "uk": ["hong kong", "hongkong", "china", "beijing", "guangzhou", "shanghai", "shenzhen", "macao", "macau"],
    "eu": ["hong kong", "hongkong", "china", "beijing", "guangzhou", "shanghai", "shenzhen", "macao", "macau"],
}

_BINARY_EXT_RE = re.compile(r"\.(pdf|docx?|pptx?|xls[xm]?|zip|rar)(?:\?|$)", re.IGNORECASE)
_KEYWORD_SPLIT_RE = re.compile(r"[，,;；/|、]+")
_DEAD_LINK_RE = re.compile(r"/(404|not-found|notfound|page-not-found|error)(/|\\.|$)", re.IGNORECASE)


def _is_binary_url(url: str) -> bool:
    return bool(_BINARY_EXT_RE.search(url or ""))


def _looks_like_dead_link(url: str) -> bool:
    return bool(_DEAD_LINK_RE.search(url or ""))


def _split_keyword_groups(keywords: str) -> List[str]:
    if not keywords:
        return []
    normalized = _KEYWORD_SPLIT_RE.sub(",", keywords)
    parts = [p.strip() for p in normalized.split(",") if p.strip()]
    return parts or [keywords.strip()]


def _contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _detect_lang(text: str) -> str:
    return "zh" if _contains_cjk(text or "") else "en"


async def _translate_text(
    llm_client: Optional[Dict[str, Any]],
    text: str,
    target_lang: str,
) -> Optional[str]:
    if not llm_client or not text.strip():
        return None
    lang_label = "Chinese" if target_lang == "zh" else "English"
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
                f"你是职位检索助手。基于输入生成 3-4 个{lang_label}检索关键词变体，"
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
            data = json.loads(raw)
            if isinstance(data, list):
                variants = [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            variants = []
    if text not in variants:
        variants.insert(0, text)
    return variants[:4]


def _format_search_keywords(groups: List[str]) -> str:
    if not groups:
        return ""
    terms = []
    for group in groups:
        cleaned = " ".join(group.split()).strip()
        if not cleaned:
            continue
        if " " in cleaned:
            terms.append(f"\"{cleaned}\"")
        else:
            terms.append(cleaned)
    return " OR ".join(terms)


def _normalize_keywords_for_cache(keywords: str) -> str:
    groups = _split_keyword_groups(keywords)
    return "|".join(groups)


def _load_sources_from_env(var_name: str) -> List[Dict[str, Any]]:
    raw = os.environ.get(var_name)
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [d for d in data if isinstance(d, dict)]
    except Exception:
        return []
    return []


def load_job_sources(region: str = "", selected_sources: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    rss_sources = _load_sources_from_env("JOBS_RSS_SOURCES_JSON")
    listing_sources = _load_sources_from_env("JOBS_LISTING_SOURCES_JSON")
    for s in rss_sources:
        s = dict(s)
        s["type"] = "rss"
        sources.append(s)
    for s in listing_sources:
        s = dict(s)
        s["type"] = "listing"
        sources.append(s)
    if not sources:
        sources = [{**s, "type": "listing"} for s in DEFAULT_LISTING_SOURCES]
    sources = [s for s in sources if s.get("url")]
    sources = filter_sources_by_region(sources, region)
    selected = selected_sources or get_region_defaults(region)
    return filter_sources_by_name(sources, selected)


def _canonicalize_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme:
        return ""
    query = [(k, v) for k, v in parse_qsl(parsed.query) if not k.lower().startswith("utm_")]
    return urlunparse(parsed._replace(query=urlencode(query), fragment=""))


def _resolve_href(base_url: str, href: str) -> str:
    if not href:
        return ""
    href = href.strip()
    if href.startswith("javascript:") or href.startswith("mailto:") or href.startswith("#"):
        return ""
    if href.startswith("//"):
        base_scheme = urlparse(base_url).scheme or "https"
        return f"{base_scheme}:{href}"
    return urljoin(base_url, href)

JOB_LINK_HINTS = {
    "jobs.ac.uk": {"include": [r"/job/", r"jobid="], "exclude": [r"/search/", r"/button/"]},
    "timeshighereducation.com": {"include": [r"/unijobs/"], "exclude": [r"/unijobs/listings"]},
    "higheredjobs.com": {"include": [r"/details.cfm", r"/job.cfm"], "exclude": [r"/search/"]},
    "academicjobsonline.org": {"include": [r"/ajo/jobs/"], "exclude": []},
    "chroniclevitae.com": {"include": [r"/jobs/"], "exclude": [r"/job_search"]},
    "nature.com": {"include": [r"/naturecareers/jobs/"], "exclude": [r"/search"]},
    "science.org": {"include": [r"/careers/"], "exclude": [r"/search"]},
    "euraxess.ec.europa.eu": {"include": [r"/jobs/"], "exclude": [r"/search$"]},
    "universitypositions.eu": {"include": [r"/jobs/"], "exclude": [r"/jobs$"]},
    "jobbnorge.no": {"include": [r"/job"], "exclude": []},
    "seek.com.au": {"include": [r"/job/"], "exclude": [r"/search"]},
    "academics.com": {"include": [r"/jobs/"], "exclude": [r"/jobs$"]},
    "euraxess": {"include": [r"/jobs/"], "exclude": []},
}


def _match_job_hint(host: str) -> Optional[Dict[str, List[str]]]:
    if not host:
        return None
    for key, rules in JOB_LINK_HINTS.items():
        if host == key or host.endswith(f".{key}") or key in host:
            return rules
    return None


def _looks_like_job_link(href: str, text: str, source_name: str = "", base_url: str = "") -> bool:
    target_tokens = [
        "job",
        "jobs",
        "position",
        "vacancy",
        "faculty",
        "professor",
        "lectur",
        "postdoc",
        "phd",
        "research",
        "career",
    ]
    lower_href = href.lower() if href else ""
    lower_text = text.lower() if text else ""
    if _looks_like_dead_link(lower_href):
        return False
    noise_tokens = ["login", "signin", "signup", "register", "auth", "account", "cookie", "privacy"]
    noise_text = [
        "skip to main content",
        "home",
        "home page",
        "contact",
        "about",
        "advertise",
        "terms",
        "policy",
        "faq",
        "date placed",
        "closing date",
        "relevance",
        "career advice",
        "find a job",
    ]
    if any(nt in lower_href for nt in noise_tokens):
        return False
    if any(nt in lower_text for nt in noise_text):
        return False
    if _is_binary_url(lower_href):
        return False
    if re.search(r"\.(png|jpg|jpeg|gif|svg|css|js|ico|xml|mp4|webp|bmp|tiff)(?:\?|$)", lower_href):
        return False
    parsed = urlparse(href)
    host = parsed.netloc or urlparse(base_url).netloc
    hint = _match_job_hint(source_name or host)
    if hint:
        if any(re.search(pattern, lower_href) for pattern in hint.get("exclude", [])):
            return False
        if any(re.search(pattern, lower_href) for pattern in hint.get("include", [])):
            return True
        return False
    return any(tok in lower_href for tok in target_tokens) or any(tok in lower_text for tok in target_tokens)


async def _fetch_rss(url: str, timeout: int = 20) -> str:
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


def _parse_rss(xml_text: str, source: Dict[str, Any]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if feedparser:
        parsed = feedparser.parse(xml_text)
        for entry in parsed.entries:
            title = (entry.get("title") or "").strip()
            link = entry.get("link") or ""
            date = entry.get("published") or entry.get("updated") or ""
            summary = entry.get("summary") or ""
            items.append(_normalize_job_item(title, link, date, summary, source))
        return [i for i in items if i.get("link")]

    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return items

    tag = root.tag.lower()
    if tag.endswith("feed"):
        for entry in root.findall(".//{*}entry"):
            title = (entry.findtext("{*}title") or "").strip()
            link_el = entry.find("{*}link")
            link = link_el.get("href") if link_el is not None else (entry.findtext("{*}link") or "")
            date = entry.findtext("{*}updated") or entry.findtext("{*}published") or ""
            summary = entry.findtext("{*}summary") or ""
            items.append(_normalize_job_item(title, link, date, summary, source))
    else:
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            date = item.findtext("pubDate") or ""
            summary = item.findtext("description") or ""
            items.append(_normalize_job_item(title, link, date, summary, source))
    return [i for i in items if i.get("link")]


async def _fetch_listing(
    url: str, app_state: Any, source: Dict[str, Any], timeout: int = 20
) -> List[Dict[str, Any]]:
    source_name = source.get("name") or ""
    links, html = await _fetch_page_links(url, app_state, timeout, source_name)
    items: List[Dict[str, Any]] = []
    if html:
        items.extend(_extract_job_cards_from_html(html, url, source))
    pagination_links = _extract_pagination_links(html, url) if html else []
    extra_pages = pagination_links[:DEFAULT_PAGINATION_PAGES]
    for page_url in extra_pages:
        page_links, page_html = await _fetch_page_links(page_url, app_state, timeout, source_name)
        links.extend(page_links)
        if page_html:
            items.extend(_extract_job_cards_from_html(page_html, page_url, source))
    links = _dedupe_links(links)
    if len(items) < 5:
        for href, text in links:
            items.append(_normalize_job_item(text, href, "", "", source))
    return _dedupe_items(items)


async def _fetch_page_links(
    url: str, app_state: Any, timeout: int, source_name: str = ""
) -> Tuple[List[Tuple[str, str]], Optional[str]]:
    if _is_binary_url(url):
        return [], None
    crawler = getattr(app_state, "shared_crawler", None)
    html: Optional[str] = None
    candidates: List[Tuple[str, str]] = []
    if crawler and CrawlerRunConfig and CacheMode:
        try:
            config = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,
                page_timeout=timeout * 1000,
                wait_for="body",
                remove_overlay_elements=True,
                wait_for_images=False,
            )
            result = await crawler.arun(url=url, config=config)
            if getattr(result, "success", False):
                candidates.extend(_extract_links_from_crawl4ai(result, url, source_name))
                html = getattr(result, "html", None) or getattr(result, "cleaned_html", None)
                markdown = getattr(result, "markdown", None)
                if html:
                    candidates.extend(_extract_links_from_html(html, url, source_name))
                elif markdown:
                    candidates.extend(_extract_links_from_markdown(markdown, url, source_name))
        except Exception:
            pass
    if not candidates or html is None:
        http_crawler = CrawlService(timeout=timeout)
        html = await http_crawler.fetch(url)
        if html:
            candidates.extend(_extract_links_from_html(html, url, source_name))
    return _dedupe_links(candidates), html


def _extract_links_from_html(html: str, base_url: str, source_name: str = "") -> List[Tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    candidates: List[Tuple[str, str]] = []
    for a in soup.find_all("a"):
        if a.find_parent(["nav", "header", "footer", "aside"]):
            continue
        raw_href = a.get("href") or ""
        href = _resolve_href(base_url, raw_href)
        if not href:
            continue
        parsed = urlparse(href)
        if parsed.scheme not in {"http", "https"}:
            continue
        text = a.get_text(strip=True) or a.get("aria-label") or a.get("title") or ""
        if _looks_like_job_link(href, text, source_name, base_url):
            candidates.append((href, text))
    return candidates


def _extract_links_from_markdown(markdown: str, base_url: str, source_name: str = "") -> List[Tuple[str, str]]:
    matches = re.findall(r"\[([^\]]+)\]\((https?://[^)]+)\)", markdown or "")
    candidates: List[Tuple[str, str]] = []
    for text, href in matches:
        if _looks_like_job_link(href, text, source_name, base_url):
            candidates.append((href, text))
    return candidates


def _walk_json_ld(data: Any) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if isinstance(data, dict):
        items.append(data)
        for value in data.values():
            items.extend(_walk_json_ld(value))
    elif isinstance(data, list):
        for value in data:
            items.extend(_walk_json_ld(value))
    return items


def _is_job_posting(obj: Dict[str, Any]) -> bool:
    job_type = obj.get("@type") or obj.get("type")
    if isinstance(job_type, list):
        return any(str(t).lower() == "jobposting" for t in job_type)
    if isinstance(job_type, str):
        return "jobposting" in job_type.lower()
    return False


def _extract_location_from_json_ld(job: Dict[str, Any]) -> str:
    location = job.get("jobLocation")
    if isinstance(location, list) and location:
        location = location[0]
    if isinstance(location, dict):
        address = location.get("address")
        if isinstance(address, dict):
            parts = [
                address.get("addressLocality"),
                address.get("addressRegion"),
                address.get("addressCountry"),
            ]
            return ", ".join([p for p in parts if p])
        if isinstance(address, str):
            return address
    if isinstance(location, str):
        return location
    return ""


def _extract_org_from_json_ld(job: Dict[str, Any]) -> str:
    org = job.get("hiringOrganization")
    if isinstance(org, list) and org:
        org = org[0]
    if isinstance(org, dict):
        return org.get("name") or ""
    if isinstance(org, str):
        return org
    return ""


def _extract_jobs_from_json_ld(html: str, base_url: str, source: Dict[str, Any]) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    items: List[Dict[str, Any]] = []
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        for obj in _walk_json_ld(data):
            if not isinstance(obj, dict) or not _is_job_posting(obj):
                continue
            title = (obj.get("title") or obj.get("name") or "").strip()
            link = obj.get("url") or obj.get("sameAs") or ""
            link = _resolve_href(base_url, link) if link else ""
            date = obj.get("validThrough") or obj.get("datePosted") or ""
            summary = obj.get("description") or ""
            org = _extract_org_from_json_ld(obj)
            location = _extract_location_from_json_ld(obj)
            if title and link:
                items.append(_normalize_job_item(title, link, date, summary, source, org=org, location=location))
    return items


def _extract_jobs_from_jobs_ac_uk(html: str, base_url: str, source: Dict[str, Any]) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    items: List[Dict[str, Any]] = []
    for link_el in soup.select('a[href*="/job/"], a[href*="jobid="]'):
        raw_href = link_el.get("href") or ""
        href = _resolve_href(base_url, raw_href)
        if not href:
            continue
        title = link_el.get_text(strip=True) or link_el.get("aria-label") or link_el.get("title") or ""
        if not title:
            continue
        if not _looks_like_job_link(href, title, source.get("name") or "", base_url):
            continue
        container = link_el.find_parent(["article", "div", "li"]) or link_el.parent
        org = ""
        location = ""
        date = ""
        if container:
            org = (
                container.get("data-employer")
                or container.get("data-organisation")
                or container.get("data-organization")
                or ""
            )
            location = container.get("data-location") or ""
            date = container.get("data-closing-date") or ""
            if not org:
                org = _extract_text_by_class(container, ["employer", "organisation", "organization", "company", "institution"])
            if not location:
                location = _extract_text_by_class(container, ["location", "region", "city", "country"])
            if not date:
                date = _extract_text_by_class(container, ["closing", "expires", "date", "deadline"])
            if not date:
                text = container.get_text(" ", strip=True)
                match = re.search(r"(Expires|Closing)\\s*(\\d{1,2}\\s+[A-Za-z]{3,9}\\s+\\d{4})", text, re.I)
                if match:
                    date = match.group(0)
        items.append(_normalize_job_item(title, href, date, "", source, org=org, location=location))
    return _dedupe_items(items)


def _extract_text_by_class(container: Any, patterns: List[str]) -> str:
    for pattern in patterns:
        el = container.find(class_=re.compile(pattern, re.I))
        if not el:
            continue
        text = el.get_text(" ", strip=True)
        if text:
            return text
    return ""


def _extract_date_from_container(container: Any) -> str:
    time_el = container.find("time")
    if time_el:
        return (time_el.get("datetime") or time_el.get_text(strip=True) or "").strip()
    date_text = _extract_text_by_class(container, ["date", "deadline", "closing", "posted", "expire", "expiry"])
    if date_text:
        return date_text
    text = container.get_text(" ", strip=True)
    match = re.search(r"\b\d{4}-\d{1,2}-\d{1,2}\b", text)
    if match:
        return match.group(0)
    match = re.search(r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}\b", text)
    if match:
        return match.group(0)
    return ""


def _extract_job_cards_from_html(html: str, base_url: str, source: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = _extract_jobs_from_json_ld(html, base_url, source)
    if items:
        return items
    source_name = source.get("name") or ""
    if "jobs.ac.uk" in source_name or "jobs.ac.uk" in urlparse(base_url).netloc:
        items = _extract_jobs_from_jobs_ac_uk(html, base_url, source)
        if items:
            return items
    soup = BeautifulSoup(html, "lxml")
    containers = soup.find_all(["article", "div", "li"], class_=re.compile(r"(job|result|listing|vacancy|position)", re.I))
    cards: List[Dict[str, Any]] = []
    for container in containers:
        link_el = container.find("a", href=True)
        if not link_el:
            continue
        href = _resolve_href(base_url, link_el.get("href") or "")
        if not href:
            continue
        title = link_el.get_text(strip=True) or ""
        if not title:
            continue
        if not _looks_like_job_link(href, title, source.get("name") or "", base_url):
            continue
        org = _extract_text_by_class(container, ["org", "organisation", "organization", "company", "employer", "institution"])
        location = _extract_text_by_class(container, ["location", "city", "region", "country", "place"])
        date = _extract_date_from_container(container)
        cards.append(_normalize_job_item(title, href, date, "", source, org=org, location=location))
    return cards


def _extract_pagination_links(html: str, base_url: str) -> List[str]:
    soup = BeautifulSoup(html, "lxml")
    parsed_base = urlparse(base_url)
    candidates: List[str] = []
    for a in soup.find_all("a"):
        raw_href = a.get("href") or ""
        text = a.get_text(strip=True) or ""
        href = _resolve_href(base_url, raw_href)
        if not href:
            continue
        if _looks_like_pagination_link(href, text, parsed_base.netloc):
            candidates.append(href)
    return _dedupe_urls(candidates)


def _looks_like_pagination_link(href: str, text: str, base_host: str) -> bool:
    parsed = urlparse(href)
    if parsed.netloc and parsed.netloc != base_host:
        return False
    lower_href = href.lower()
    lower_text = (text or "").lower()
    if any(tok in lower_text for tok in ["next", "older", "more", "next ›", "›", "»"]):
        return True
    if any(tok in lower_href for tok in ["page=", "p=", "start=", "offset=", "/page/"]):
        return True
    if lower_text.isdigit():
        return True
    return False


def _dedupe_urls(urls: List[str]) -> List[str]:
    seen = set()
    deduped = []
    for url in urls:
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(url)
    return deduped


def _dedupe_domains(domains: List[str]) -> List[str]:
    seen = set()
    deduped: List[str] = []
    for domain in domains:
        value = _normalize_domain(domain)
        if not value or value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return deduped


def _dedupe_search_results(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    deduped: List[Dict[str, Any]] = []
    for item in items:
        url = item.get("url") or ""
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(item)
    return deduped


def _extract_links_from_crawl4ai(result: Any, base_url: str, source_name: str = "") -> List[Tuple[str, str]]:
    candidates: List[Tuple[str, str]] = []
    links = getattr(result, "links", None)
    if not isinstance(links, dict):
        return candidates
    for items in links.values():
        if not isinstance(items, list):
            continue
        for item in items:
            href = ""
            text = ""
            if isinstance(item, dict):
                href = item.get("href") or item.get("url") or item.get("link") or ""
                text = item.get("text") or item.get("title") or ""
            elif isinstance(item, str):
                href = item
            if not href:
                continue
            href = _resolve_href(base_url, href)
            if not href:
                continue
            if _looks_like_job_link(href, text, source_name, base_url):
                candidates.append((href, text))
    return candidates


def _dedupe_links(candidates: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    deduped: List[Tuple[str, str]] = []
    seen = set()
    for href, text in candidates:
        canon = _canonicalize_url(href)
        if not canon:
            continue
        if canon in seen:
            continue
        seen.add(canon)
        deduped.append((canon, text))
    return deduped[:DEFAULT_MAX_LINKS_PER_PAGE]


def _normalize_job_item(
    title: str,
    link: str,
    date: str,
    summary: str,
    source: Dict[str, Any],
    org: str = "",
    location: str = "",
) -> Dict[str, Any]:
    now = datetime.utcnow().isoformat()
    return {
        "title": title or link,
        "org": org or source.get("org", ""),
        "location": location or source.get("location", ""),
        "date": date or "",
        "link": _canonicalize_url(link),
        "source": source.get("name") or source.get("url"),
        "region": source.get("region", ""),
        "summary": summary or "",
        "updated_at": now,
    }


def _dedupe_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen_links = set()
    seen_keys = set()
    deduped: List[Dict[str, Any]] = []
    for item in items:
        link = item.get("link") or ""
        if not link:
            continue
        key = _normalize_text(" ".join([item.get("title", ""), item.get("org", ""), item.get("date", "")]))
        if link in seen_links or key in seen_keys:
            continue
        if fuzz:
            duplicate = False
            for existing in deduped[-50:]:
                existing_key = _normalize_text(
                    " ".join([existing.get("title", ""), existing.get("org", ""), existing.get("date", "")])
                )
                if not existing_key:
                    continue
                if fuzz.token_set_ratio(key, existing_key) >= 92:
                    duplicate = True
                    break
            if duplicate:
                continue
        seen_links.add(link)
        if key:
            seen_keys.add(key)
        deduped.append(item)
    return deduped


def _normalize_text(text: str) -> str:
    return "".join(ch.lower() for ch in text if ch.isalnum())


def _normalize_domain(domain: str) -> str:
    if not domain:
        return ""
    value = domain.strip().lower()
    if value.startswith("http"):
        value = urlparse(value).netloc
    if value.startswith("www."):
        value = value[4:]
    return value


def _normalize_custom_sites(raw_sites: Optional[List[str]]) -> Tuple[List[str], List[str]]:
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
        cleaned = urlunparse(parsed._replace(fragment=""))
        urls.append(cleaned)
        domain = _normalize_domain(parsed.netloc)
        if domain and domain not in domains:
            domains.append(domain)
    return urls, domains


def _domain_allowed(url: str, allowed: List[str]) -> bool:
    if not allowed:
        return True
    host = _normalize_domain(urlparse(url).netloc)
    if not host:
        return False
    for domain in allowed:
        if host == domain or host.endswith(f".{domain}"):
            return True
    return False


def _build_search_domains(selected_sources: Optional[List[str]], region: str) -> List[str]:
    domains = selected_sources or get_region_defaults(region)
    return [d for d in (_normalize_domain(s) for s in domains) if d]


def _expand_level_keywords(levels: List[str]) -> List[str]:
    terms: List[str] = []
    for level in levels:
        for term in JOB_LEVELS.get(level, []):
            if term not in terms:
                terms.append(term)
    return terms


def _apply_level_filter(items: List[Dict[str, Any]], levels: List[str]) -> List[Dict[str, Any]]:
    if not levels:
        return items
    terms = [t.lower() for t in _expand_level_keywords(levels)]
    if not terms:
        return items
    filtered: List[Dict[str, Any]] = []
    for item in items:
        hay = " ".join([item.get("title", ""), item.get("org", ""), item.get("summary", "")]).lower()
        if any(term in hay for term in terms):
            filtered.append(item)
    return filtered


def _apply_keyword_filter(items: List[Dict[str, Any]], keywords: str) -> List[Dict[str, Any]]:
    groups = _split_keyword_groups(keywords)
    if not groups:
        return items
    filtered: List[Dict[str, Any]] = []
    for item in items:
        hay = " ".join([item.get("title", ""), item.get("org", ""), item.get("summary", "")]).lower()
        matched = False
        for group in groups:
            tokens = [t for t in group.lower().split() if t]
            if tokens and all(token in hay for token in tokens):
                matched = True
                break
        if not matched and fuzz:
            for group in groups:
                if fuzz.partial_ratio(group.lower(), hay) >= 90:
                    matched = True
                    break
        if matched:
            filtered.append(item)
    return filtered


def _filter_region_mismatch(items: List[Dict[str, Any]], region: str) -> List[Dict[str, Any]]:
    region_key = (region or "").strip().lower()
    blocked = REGION_BLOCKLIST.get(region_key, [])
    if not blocked:
        return items
    filtered: List[Dict[str, Any]] = []
    for item in items:
        text = " ".join([item.get("location", ""), item.get("org", "")]).lower()
        if text and any(tok in text for tok in blocked):
            continue
        filtered.append(item)
    return filtered


async def _crawl_keyword_sources(
    keywords: str,
    region: str,
    selected_sources: Optional[List[str]],
    app_state: Any,
) -> List[Dict[str, Any]]:
    sources = build_keyword_sources(keywords, region, selected_sources)
    if not sources:
        return []
    collected: List[Dict[str, Any]] = []
    sem = asyncio.Semaphore(4)

    async def handle_source(src: Dict[str, Any]):
        async with sem:
            try:
                collected.extend(await _fetch_listing(src["url"], app_state, src))
            except Exception:
                return

    await asyncio.gather(*(handle_source(s) for s in sources))
    return _dedupe_items(collected)


async def _fetch_html(url: str, app_state: Any, timeout: int = 20) -> Optional[str]:
    if _is_binary_url(url):
        return None
    crawler = getattr(app_state, "shared_crawler", None)
    if crawler and CrawlerRunConfig and CacheMode:
        try:
            config = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,
                page_timeout=timeout * 1000,
                wait_for="body",
                remove_overlay_elements=True,
                wait_for_images=False,
            )
            result = await crawler.arun(url=url, config=config)
            if getattr(result, "success", False):
                return getattr(result, "html", None) or getattr(result, "cleaned_html", None)
        except Exception:
            pass
    http_crawler = CrawlService(timeout=timeout)
    return await http_crawler.fetch(url)


def _extract_job_detail_from_html(html: str, base_url: str) -> Dict[str, str]:
    detail_items = _extract_jobs_from_json_ld(html, base_url, {"name": ""})
    if detail_items:
        first = detail_items[0]
        return {
            "title": first.get("title", ""),
            "org": first.get("org", ""),
            "location": first.get("location", ""),
            "date": first.get("date", ""),
            "summary": first.get("summary", ""),
        }
    soup = BeautifulSoup(html, "lxml")
    title_el = soup.find("h1") or soup.find("h2")
    title = title_el.get_text(strip=True) if title_el else ""
    org = _extract_text_by_class(soup, ["org", "organisation", "organization", "company", "employer", "institution"])
    location = _extract_text_by_class(soup, ["location", "city", "region", "country", "place"])
    date = _extract_date_from_container(soup)
    summary = ""
    meta_desc = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
    if meta_desc and meta_desc.get("content"):
        summary = meta_desc.get("content") or ""
    return {"title": title, "org": org, "location": location, "date": date, "summary": summary}


async def _hydrate_job_details(items: List[Dict[str, Any]], app_state: Any) -> None:
    candidates = [
        item
        for item in items
        if item.get("link") and (not item.get("org") or not item.get("location") or not item.get("date"))
    ]
    if not candidates:
        return
    sem = asyncio.Semaphore(4)

    async def handle(item: Dict[str, Any]) -> None:
        async with sem:
            html = await _fetch_html(item["link"], app_state, timeout=20)
            if not html:
                return
            detail = _extract_job_detail_from_html(html, item["link"])
            for key in ["title", "org", "location", "date", "summary"]:
                if detail.get(key) and not item.get(key):
                    item[key] = detail[key]

    await asyncio.gather(*(handle(item) for item in candidates[:DEFAULT_DETAIL_FETCH_LIMIT]))


async def _expand_search_results(
    search_results: List[Dict[str, Any]],
    app_state: Any,
    region: str,
    selected_sources: Optional[List[str]],
) -> List[Dict[str, Any]]:
    domains = _build_search_domains(selected_sources, region)
    seeds = [
        item
        for item in search_results
        if item.get("url") and _domain_allowed(item.get("url", ""), domains)
    ]
    expanded: List[Dict[str, Any]] = []
    for seed in seeds[:DEFAULT_SEARCH_SEED_LIMIT]:
        url = seed.get("url") or ""
        if not url:
            continue
        domain = _normalize_domain(urlparse(url).netloc)
        source = {
            "name": domain or urlparse(url).netloc,
            "url": url,
            "region": region or "global",
            "type": "listing",
        }
        title = seed.get("title") or ""
        summary = seed.get("content") or ""
        if _looks_like_job_link(url, title, source.get("name") or "", url):
            expanded.append(_normalize_job_item(title, url, "", summary, source))
            continue
        try:
            expanded.extend(await _fetch_listing(url, app_state, source))
        except Exception:
            continue
        if len(expanded) >= DEFAULT_SEARCH_EXPAND_MAX_ITEMS:
            break
    return _dedupe_items(expanded)


async def refresh_jobs(
    app_state: Any,
    force: bool = False,
    keywords: str = "",
    region: str = "",
    selected_sources: Optional[List[str]] = None,
) -> Dict[str, Any]:
    store = getattr(app_state, "jobs_store", None)
    if store is None:
        return {"inserted": 0, "errors": ["jobs store not configured"], "sources": []}

    if not force and store.last_refresh_at:
        if datetime.utcnow() - store.last_refresh_at < timedelta(seconds=DEFAULT_REFRESH_INTERVAL_SECONDS):
            return {"inserted": 0, "errors": [], "sources": [], "note": "refresh skipped (recent)"}

    sources = load_job_sources(region, selected_sources)
    keyword_sources = build_keyword_sources(keywords, region, selected_sources)
    if keyword_sources:
        sources = keyword_sources + sources
    sources = _dedupe_source_urls(sources)
    errors: List[str] = []
    collected: List[Dict[str, Any]] = []
    providers = getattr(app_state, "providers", None)
    search_svc = SearchService(providers) if providers else None
    sem = asyncio.Semaphore(4)

    async def handle_source(src: Dict[str, Any]):
        async with sem:
            try:
                if src.get("type") == "rss":
                    xml = await _fetch_rss(src["url"])
                    collected.extend(_parse_rss(xml, src))
                else:
                    items = await _fetch_listing(src["url"], app_state, src)
                    collected.extend(items)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{src.get('name') or src.get('url')}: {exc}")

    await asyncio.gather(*(handle_source(s) for s in sources))

    if keywords and search_svc and not collected:
        errors.append("No crawl results. Try switching to SEARCH or BOTH mode.")
    deduped = _dedupe_items(collected)
    await _hydrate_job_details(deduped, app_state)
    inserted = await store.upsert_jobs(deduped)
    store.last_refresh_at = datetime.utcnow()
    return {
        "inserted": inserted,
        "sources": sources,
        "errors": errors,
        "last_refresh_at": store.last_refresh_at.isoformat(),
        "total_collected": len(collected),
        "total_deduped": len(deduped),
    }


async def search_jobs(
    app_state: Any,
    keywords: str,
    region: str,
    posted_within_days: int,
    auto_refresh: bool = True,
    mode: str = "both",
    selected_sources: Optional[List[str]] = None,
    levels: Optional[List[str]] = None,
    auto_translate: bool = True,
    fuzzy: bool = True,
    custom_sites: Optional[List[str]] = None,
) -> Dict[str, Any]:
    t0 = datetime.utcnow()
    store = getattr(app_state, "jobs_store", None)
    cache = getattr(app_state, "cache", None)
    providers = getattr(app_state, "providers", None)
    llm_client = getattr(app_state, "llm", None)
    search_svc = SearchService(providers) if providers else None
    if store is None:
        return {"result": [], "sources": [], "stats": {}, "errors": ["jobs store not configured"]}

    mode_key = (mode or "both").lower()
    if mode_key not in {"crawl", "search", "both"}:
        mode_key = "both"
    selected_sources = normalize_source_list(selected_sources)
    custom_urls, custom_domains = _normalize_custom_sites(custom_sites)
    query_lang = _detect_lang(keywords)
    translated_keywords = ""
    search_keywords = keywords
    errors: List[str] = []
    if auto_translate and llm_client and keywords:
        if query_lang == "zh":
            translated_keywords = await _translate_text(llm_client, keywords, "en") or ""
            if translated_keywords:
                search_keywords = translated_keywords
        elif query_lang == "en":
            search_keywords = keywords
    elif auto_translate and keywords and not llm_client:
        errors.append("LLM not configured. Auto-translation skipped.")

    keywords_cache = _normalize_keywords_for_cache(search_keywords)
    requested_sources = selected_sources or get_region_defaults(region)
    cache_sources = [*requested_sources, *custom_domains] if custom_domains else requested_sources
    level_keys = ",".join(sorted(levels or []))
    cache_key = (
        f"jobs:search:{keywords_cache}:{region}:{posted_within_days}:{mode_key}:"
        f"{','.join(cache_sources)}:{level_keys}:{int(auto_translate)}:{int(fuzzy)}"
    )
    if cache:
        cached = cache.get(cache_key)
        if cached:
            return cached
    use_crawl = mode_key in {"crawl", "both"}
    use_search = mode_key in {"search", "both"}

    refresh_summary: Optional[Dict[str, Any]] = None
    if auto_refresh and use_crawl:
        force_refresh = bool(keywords or selected_sources)
        if store.last_refresh_at is None:
            refresh_summary = await refresh_jobs(
                app_state,
                force=force_refresh,
                keywords=search_keywords,
                region=region,
                selected_sources=selected_sources,
            )
        elif keywords or selected_sources:
            refresh_summary = await refresh_jobs(
                app_state,
                force=force_refresh,
                keywords=search_keywords,
                region=region,
                selected_sources=selected_sources,
            )

    results: List[Dict[str, Any]] = []
    crawl_count = 0
    if use_crawl:
        apply_keyword_filter = False
        if not region:
            results = await store.query_jobs(keywords, "", posted_within_days, apply_keyword_filter)
        else:
            global_sources = [s for s in requested_sources if SOURCE_REGION_MAP.get(s) == "global"]
            regional_sources = [s for s in requested_sources if s not in global_sources]
            if regional_sources and region != "global":
                results.extend(await store.query_jobs(keywords, region, posted_within_days, apply_keyword_filter))
            if global_sources or region == "global":
                results.extend(await store.query_jobs(keywords, "global", posted_within_days, apply_keyword_filter))
        results = _dedupe_items(results)
        results = _filter_crawl_results(results, requested_sources, region, custom_domains=custom_domains)
        crawl_count = len(results)
    if refresh_summary and refresh_summary.get("errors"):
        errors.extend(refresh_summary.get("errors", []))
    search_seed_count = 0
    search_expand_count = 0
    search_fallback_count = 0
    if use_search and search_keywords and search_svc:
        try:
            search_domains = _build_search_domains(requested_sources, region)
            if custom_domains:
                search_domains = _dedupe_domains([*search_domains, *custom_domains])
            level_terms = _expand_level_keywords(levels or [])
            extra_terms = " ".join(level_terms[:3]) if level_terms else ""
            region_hint = {
                "uk": "UK",
                "us": "USA",
                "eu": "Europe",
                "germany": "Germany",
                "anz": "Australia",
            }.get(region, "")
            variants = await _expand_query_variants(llm_client, search_keywords, query_lang, fuzzy)
            search_terms = _format_search_keywords(variants) or search_keywords
            search_query = f"{search_terms} academic jobs {region_hint} {extra_terms}".strip()
            search_results, provider_name = await search_svc.search(
                search_query,
                max_results=DEFAULT_SEARCH_MAX_RESULTS,
                include_domains=search_domains,
            )
            search_seed_count = len(search_results)
            if not search_results and search_domains:
                fallback_results: List[Dict[str, Any]] = []
                for domain in search_domains[:2]:
                    site_query = f"site:{domain} {search_terms} academic jobs {region_hint} {extra_terms}".strip()
                    extra_results, _ = await search_svc.search(
                        site_query,
                        max_results=min(DEFAULT_SEARCH_MAX_RESULTS, 8),
                        include_domains=None,
                    )
                    fallback_results.extend(extra_results)
                if fallback_results:
                    errors.append("Site filter not matched. Used site:domain fallback.")
                    filtered_fallback = [
                        item
                        for item in _dedupe_search_results(fallback_results)
                        if _looks_like_job_link(item.get("url") or "", item.get("title") or "", "", "")
                    ]
                    search_results = filtered_fallback[:DEFAULT_SEARCH_MAX_RESULTS]
                    search_seed_count = len(search_results)
            if not search_results and not selected_sources:
                broad_results, broad_provider = await search_svc.search(
                    search_query,
                    max_results=DEFAULT_SEARCH_MAX_RESULTS,
                    include_domains=None,
                )
                if broad_results:
                    errors.append("Site filter not matched. Expanded to global search.")
                    search_results = broad_results
                    provider_name = broad_provider
                    search_seed_count = len(search_results)
            search_items = await _expand_search_results(search_results, app_state, region, selected_sources)
            search_expand_count = len(search_items)
            if not search_items and search_results:
                now = datetime.utcnow().isoformat()
                search_items = [
                    {
                        "title": item.get("title") or item.get("url"),
                        "org": "",
                        "location": "",
                        "date": "",
                        "link": _canonicalize_url(item.get("url") or ""),
                        "source": f"search:{provider_name}",
                        "region": region or "global",
                        "summary": item.get("content") or "",
                        "updated_at": now,
                    }
                    for item in search_results
                    if (
                        item.get("url")
                        and _domain_allowed(item.get("url", ""), search_domains)
                        and _looks_like_job_link(item.get("url") or "", item.get("title") or "", "", "")
                    )
                ]
            if (not search_items or search_expand_count < 3) and search_keywords:
                fallback_items = await _crawl_keyword_sources(search_keywords, region, selected_sources, app_state)
                search_fallback_count = len(fallback_items)
                if fallback_items:
                    search_items = _dedupe_items(search_items + fallback_items)
            await _hydrate_job_details(search_items, app_state)
            results = _dedupe_items(results + search_items)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
    if use_crawl and custom_urls:
        custom_items: List[Dict[str, Any]] = []
        for url in custom_urls:
            domain = _normalize_domain(urlparse(url).netloc)
            source = {
                "name": domain or urlparse(url).netloc,
                "url": url,
                "region": region or "global",
                "type": "listing",
            }
            try:
                custom_items.extend(await _fetch_listing(url, app_state, source))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{url}: {exc}")
        custom_items = _dedupe_items(custom_items)
        await _hydrate_job_details(custom_items, app_state)
        results = _dedupe_items(results + custom_items)
    raw_count = len(results)
    filter_keywords = search_keywords if translated_keywords else keywords
    filtered = _apply_keyword_filter(results, filter_keywords)
    if keywords and results and not filtered:
        errors.append("Keyword filter too strict. Returned relaxed results.")
        filtered = results
    filtered = _apply_level_filter(filtered, levels or [])
    filtered = _filter_region_mismatch(filtered, region)
    results = filtered
    sources = _dedupe_sources(results)
    filtered_out = max(raw_count - len(results), 0)
    stats = {
        "latency_ms": int((datetime.utcnow() - t0).total_seconds() * 1000),
        "count": len(results),
        "crawl_count": crawl_count,
        "search_seed_count": search_seed_count,
        "search_expand_count": search_expand_count,
        "search_fallback_count": search_fallback_count,
        "filtered_out": filtered_out,
        "query_used": search_keywords,
        "translated": bool(translated_keywords),
    }
    payload = {"result": results, "sources": sources, "stats": stats, "errors": errors}
    if cache:
        cache.set(cache_key, payload)
    return payload


def _dedupe_source_urls(sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    deduped: List[Dict[str, Any]] = []
    for src in sources:
        url = src.get("url") or ""
        if not url or url in seen:
            continue
        seen.add(url)
        deduped.append(src)
    return deduped


def _dedupe_sources(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    sources: List[Dict[str, Any]] = []
    for item in results:
        name = item.get("source") or ""
        if not name or name in seen:
            continue
        seen.add(name)
        sources.append({"name": name})
    return sources


def _filter_crawl_results(
    results: List[Dict[str, Any]],
    selected_sources: Optional[List[str]],
    region: str,
    custom_domains: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    allowed = selected_sources or get_region_defaults(region)
    if custom_domains:
        allowed = [*allowed, *custom_domains]
    normalized_allowed = [normalize_source_name(s) for s in allowed if s]
    if not allowed:
        return [r for r in results if not _is_search_source(r.get("source"))]
    filtered: List[Dict[str, Any]] = []
    for item in results:
        source = normalize_source_name(item.get("source") or "")
        if _is_search_source(source):
            continue
        for name in normalized_allowed:
            if source == name or name in source:
                filtered.append(item)
                break
    return filtered


def _is_search_source(source: Optional[str]) -> bool:
    return bool(source and source.startswith("search:"))


def jobs_to_csv(items: List[Dict[str, Any]]) -> str:
    output = io.StringIO()
    fieldnames = ["title", "org", "location", "deadline", "link", "source", "region", "updated_at"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for item in items:
        writer.writerow(
            {
                "title": item.get("title", ""),
                "org": item.get("org", ""),
                "location": item.get("location", ""),
                "deadline": item.get("date", ""),
                "link": item.get("link", ""),
                "source": item.get("source", ""),
                "region": item.get("region", ""),
                "updated_at": item.get("updated_at", ""),
            }
        )
    return output.getvalue()


def jobs_to_jsonl(items: List[Dict[str, Any]]) -> str:
    lines = []
    for item in items:
        lines.append(
            json.dumps(
                {
                    "title": item.get("title", ""),
                    "org": item.get("org", ""),
                    "location": item.get("location", ""),
                    "deadline": item.get("date", ""),
                    "link": item.get("link", ""),
                    "source": item.get("source", ""),
                    "region": item.get("region", ""),
                    "summary": item.get("summary", ""),
                    "updated_at": item.get("updated_at", ""),
                },
                ensure_ascii=True,
            )
        )
    return "\n".join(lines) + ("\n" if lines else "")


def jobs_to_ics(items: List[Dict[str, Any]]) -> str:
    def to_ics_date(value: str) -> str:
        try:
            dt = datetime.fromisoformat(value)
        except Exception:
            dt = datetime.utcnow()
        return dt.strftime("%Y%m%d")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//UltraEvolve//Jobs//CN",
    ]
    for item in items:
        uid = f"{item.get('link','')}"
        summary = (item.get("title") or "Job").replace("\n", " ")
        description = (item.get("summary") or "").replace("\n", " ")
        link = item.get("link") or ""
        date_str = item.get("date") or item.get("updated_at") or ""
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
                f"DTSTART;VALUE=DATE:{to_ics_date(date_str)}",
                f"SUMMARY:{summary}",
                f"DESCRIPTION:{description}",
                f"URL:{link}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
