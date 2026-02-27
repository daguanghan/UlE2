from __future__ import annotations

from datetime import datetime
import re
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from app.services.cv_analysis import analyze_cv_with_llm, extract_cv_text
from app.services.jobs_pipeline import jobs_to_csv, jobs_to_ics, jobs_to_jsonl, refresh_jobs, search_jobs as run_jobs_search
from app.services.jobs_sources import normalize_source_list
from app.services.response import build_response
from app.services.auth_guard import require_auth

router = APIRouter(prefix="/v1/jobs", tags=["jobs"])

_SPLIT_RE = re.compile(r"[,;|\\s]+")


def _parse_list(raw: str) -> list[str]:
    if not raw:
        return []
    return [s.strip() for s in _SPLIT_RE.split(raw) if s.strip()]


def _normalize_region(region: str) -> str:
    region_lower = region.strip().lower()
    alias = {
        "eu": "eu",
        "europe": "eu",
        "us": "us",
        "usa": "us",
        "uk": "uk",
        "united kingdom": "uk",
        "anz": "anz",
        "australia": "anz",
        "new zealand": "anz",
        "germany": "germany",
        "global": "global",
        "international": "global",
        "world": "global",
    }
    return alias.get(region_lower, region_lower)


def _normalize_mode(mode: str) -> str:
    mode_key = (mode or "both").lower()
    if mode_key not in {"crawl", "search", "both"}:
        return "both"
    return mode_key


@router.get("/search")
async def search_jobs(
    request: Request,
    keywords: str = Query("", description="关键词，可为空"),
    region: str = Query("", description="地区过滤，可为空"),
    posted_within_days: int = Query(30, ge=0, le=365, description="发布天数内"),
    mode: str = Query("both", description="crawl/search/both"),
    sources: str = Query("", description="站点名称，逗号分隔"),
    levels: str = Query("", description="职位类别，逗号分隔"),
    custom_sites: str = Query("", description="自定义站点，逗号或空格分隔"),
    auto_translate: bool = Query(True, description="自动翻译关键词"),
    fuzzy: bool = Query(True, description="模糊搜索"),
):
    await require_auth(request)
    if posted_within_days < 0:
        raise HTTPException(status_code=400, detail="Invalid posted_within_days")
    mode_key = _normalize_mode(mode)
    selected_sources = normalize_source_list(_parse_list(sources))
    selected_levels = _parse_list(levels)
    custom_list = _parse_list(custom_sites)
    data = await run_jobs_search(
        request.app.state,
        keywords=keywords,
        region=_normalize_region(region),
        posted_within_days=posted_within_days,
        mode=mode_key,
        selected_sources=selected_sources,
        levels=selected_levels,
        auto_translate=auto_translate,
        fuzzy=fuzzy,
        custom_sites=custom_list,
    )
    return build_response(
        request_payload={
            "keywords": keywords,
            "region": region,
            "posted_within_days": posted_within_days,
            "mode": mode_key,
            "sources": selected_sources,
            "levels": selected_levels,
            "custom_sites": custom_list,
            "auto_translate": auto_translate,
            "fuzzy": fuzzy,
        },
        result=data.get("result", []),
        sources=data.get("sources", []),
        stats=data.get("stats", {}),
        errors=data.get("errors", []),
        meta={"providers": [f"jobs:{mode_key}"]},
    )


@router.post("/refresh")
async def refresh_jobs_endpoint(
    request: Request,
    force: bool = False,
    keywords: str = Query("", description="关键词，可为空"),
    region: str = Query("", description="地区过滤，可为空"),
    sources: str = Query("", description="站点名称，逗号分隔"),
):
    await require_auth(request)
    selected_sources = [s.strip() for s in sources.split(",") if s.strip()]
    data = await refresh_jobs(
        request.app.state,
        force=force,
        keywords=keywords,
        region=_normalize_region(region),
        selected_sources=selected_sources,
    )
    return build_response(
        request_payload={
            "force": force,
            "keywords": keywords,
            "region": _normalize_region(region),
            "sources": selected_sources,
        },
        result={
            "inserted": data.get("inserted"),
            "total_collected": data.get("total_collected"),
            "total_deduped": data.get("total_deduped"),
            "last_refresh_at": data.get("last_refresh_at"),
        },
        sources=data.get("sources", []),
        stats={},
        errors=data.get("errors", []),
        meta={"providers": ["jobs:crawl"]},
    )


@router.get("/refresh")
async def refresh_jobs_endpoint_get(
    request: Request,
    force: bool = False,
    keywords: str = Query("", description="关键词，可为空"),
    region: str = Query("", description="地区过滤，可为空"),
    sources: str = Query("", description="站点名称，逗号分隔"),
):
    return await refresh_jobs_endpoint(
        request=request,
        force=force,
        keywords=keywords,
        region=region,
        sources=sources,
    )


@router.get("/export.csv")
async def export_jobs_csv(
    request: Request,
    keywords: str = Query("", description="关键词，可为空"),
    region: str = Query("", description="地区过滤，可为空"),
    posted_within_days: int = Query(30, ge=0, le=365, description="发布天数内"),
    mode: str = Query("both", description="crawl/search/both"),
    sources: str = Query("", description="站点名称，逗号分隔"),
    levels: str = Query("", description="职位类别，逗号分隔"),
    custom_sites: str = Query("", description="自定义站点，逗号或空格分隔"),
    auto_translate: bool = Query(True, description="自动翻译关键词"),
    fuzzy: bool = Query(True, description="模糊搜索"),
):
    await require_auth(request)
    mode_key = _normalize_mode(mode)
    selected_sources = normalize_source_list(_parse_list(sources))
    selected_levels = _parse_list(levels)
    custom_list = _parse_list(custom_sites)
    data = await run_jobs_search(
        request.app.state,
        keywords=keywords,
        region=_normalize_region(region),
        posted_within_days=posted_within_days,
        mode=mode_key,
        selected_sources=selected_sources,
        levels=selected_levels,
        auto_translate=auto_translate,
        fuzzy=fuzzy,
        custom_sites=custom_list,
    )
    csv_text = jobs_to_csv(data.get("result", []))
    return Response(content=csv_text, media_type="text/csv; charset=utf-8")


@router.get("/export.ics")
async def export_jobs_ics(
    request: Request,
    keywords: str = Query("", description="关键词，可为空"),
    region: str = Query("", description="地区过滤，可为空"),
    posted_within_days: int = Query(30, ge=0, le=365, description="发布天数内"),
    mode: str = Query("both", description="crawl/search/both"),
    sources: str = Query("", description="站点名称，逗号分隔"),
    levels: str = Query("", description="职位类别，逗号分隔"),
    custom_sites: str = Query("", description="自定义站点，逗号或空格分隔"),
    auto_translate: bool = Query(True, description="自动翻译关键词"),
    fuzzy: bool = Query(True, description="模糊搜索"),
):
    await require_auth(request)
    mode_key = _normalize_mode(mode)
    selected_sources = normalize_source_list(_parse_list(sources))
    selected_levels = _parse_list(levels)
    custom_list = _parse_list(custom_sites)
    data = await run_jobs_search(
        request.app.state,
        keywords=keywords,
        region=_normalize_region(region),
        posted_within_days=posted_within_days,
        mode=mode_key,
        selected_sources=selected_sources,
        levels=selected_levels,
        auto_translate=auto_translate,
        fuzzy=fuzzy,
        custom_sites=custom_list,
    )
    ics_text = jobs_to_ics(data.get("result", []))
    return Response(content=ics_text, media_type="text/calendar; charset=utf-8")


@router.get("/export.ai.jsonl")
async def export_jobs_ai_jsonl(
    request: Request,
    keywords: str = Query("", description="关键词，可为空"),
    region: str = Query("", description="地区过滤，可为空"),
    posted_within_days: int = Query(30, ge=0, le=365, description="发布天数内"),
    mode: str = Query("both", description="crawl/search/both"),
    sources: str = Query("", description="站点名称，逗号分隔"),
    levels: str = Query("", description="职位类别，逗号分隔"),
    custom_sites: str = Query("", description="自定义站点，逗号或空格分隔"),
    auto_translate: bool = Query(True, description="自动翻译关键词"),
    fuzzy: bool = Query(True, description="模糊搜索"),
):
    await require_auth(request)
    mode_key = _normalize_mode(mode)
    selected_sources = normalize_source_list(_parse_list(sources))
    selected_levels = _parse_list(levels)
    custom_list = _parse_list(custom_sites)
    data = await run_jobs_search(
        request.app.state,
        keywords=keywords,
        region=_normalize_region(region),
        posted_within_days=posted_within_days,
        mode=mode_key,
        selected_sources=selected_sources,
        levels=selected_levels,
        auto_translate=auto_translate,
        fuzzy=fuzzy,
        custom_sites=custom_list,
    )
    jsonl_text = jobs_to_jsonl(data.get("result", []))
    return Response(content=jsonl_text, media_type="application/x-ndjson; charset=utf-8")


@router.post("/cv/keywords")
async def analyze_cv_keywords(
    request: Request,
    file: UploadFile = File(...),
):
    await require_auth(request)
    if not file:
        raise HTTPException(status_code=400, detail="No file uploaded")
    raw = await file.read()
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large. Max 8MB")
    try:
        text = extract_cv_text(file.filename or "", file.content_type or "", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not text:
        raise HTTPException(status_code=400, detail="No resume text extracted")
    llm_client = getattr(request.app.state, "llm", None)
    result = await analyze_cv_with_llm(llm_client, text)
    keywords = result.get("keywords") or []
    titles = result.get("titles") or []
    suggestion = " ".join([*titles[:2], *keywords[:6]]).strip()
    result["suggested_query"] = suggestion
    return build_response(
        request_payload={"filename": file.filename, "content_type": file.content_type},
        result=result,
        sources=[{"name": "cv"}],
        stats={"chars": len(text)},
        errors=[],
    )


@router.post("/subscribe")
async def subscribe_jobs(request: Request, body: dict):
    await require_auth(request)
    filters = (body or {}).get("filters") or {}
    if not filters:
        raise HTTPException(status_code=400, detail="Filters required")
    subscriptions = getattr(request.app.state, "jobs_subscriptions", None)
    if subscriptions is None:
        subscriptions = []
        request.app.state.jobs_subscriptions = subscriptions
    sub_id = uuid4().hex
    subscriptions.append({"id": sub_id, "filters": filters, "created_at": datetime.utcnow().isoformat()})
    return build_response(
        request_payload={"filters": filters},
        result={"subscription_id": sub_id},
        sources=[],
        stats={},
        errors=[],
        meta={},
    )
