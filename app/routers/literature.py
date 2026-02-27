from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from app.services.literature_pipeline import run_literature_pipeline
from app.services.literature_exports import (
    build_bibtex,
    build_html_report,
    build_jsonl_export,
    build_markdown_report,
    build_ris,
    html_to_pdf_bytes,
)
from app.services.response import build_response
from app.services.auth_guard import require_auth

router = APIRouter(prefix="/v1/literature", tags=["literature"])

_SPLIT_RE = re.compile(r"[,;|\\s]+")


def _parse_list(raw: str) -> list[str]:
    if not raw:
        return []
    return [s.strip() for s in _SPLIT_RE.split(raw) if s.strip()]


def _normalize_mode(mode: str) -> str:
    mode_key = (mode or "both").strip().lower()
    if mode_key not in {"search", "crawl", "both"}:
        return "both"
    return mode_key


@router.get("/search")
async def search_literature(
    request: Request,
    q: str = Query(..., min_length=3, description="检索问题/主题"),
    mode: str = Query("both", description="crawl/search/both"),
    sources: str = Query("", description="数据库来源，逗号分隔"),
    fuzzy: bool = Query(True, description="是否启用模糊检索"),
    auto_translate: bool = Query(True, description="是否启用自动翻译"),
    size: str = Query("10", description="结果数量: 10/25 或自定义数字"),
    custom_sites: str = Query("", description="自定义站点，逗号或空格分隔"),
):
    await require_auth(request)
    if not q.strip():
        raise HTTPException(status_code=400, detail="Query is required")
    mode_key = _normalize_mode(mode)
    selected_sources = _parse_list(sources)
    custom_list = _parse_list(custom_sites)
    data = await run_literature_pipeline(
        q,
        request.app.state,
        mode=mode_key,
        selected_sources=selected_sources,
        fuzzy=fuzzy,
        auto_translate=auto_translate,
        size=size,
        custom_sites=custom_list,
    )
    return build_response(
        request_payload={
            "query": q,
            "mode": mode_key,
            "sources": selected_sources,
            "fuzzy": fuzzy,
            "auto_translate": auto_translate,
            "size": size,
            "custom_sites": custom_list,
        },
        result=data.get("result", ""),
        sources=data.get("sources", []),
        stats=data.get("stats", {}),
        errors=data.get("errors", []),
        meta=data.get("meta", {}),
    )


async def _run_pipeline_for_export(
    request: Request,
    q: str,
    mode: str,
    sources: str,
    fuzzy: bool,
    auto_translate: bool,
    size: str,
    custom_sites: str,
) -> dict:
    mode_key = _normalize_mode(mode)
    selected_sources = _parse_list(sources)
    custom_list = _parse_list(custom_sites)
    return await run_literature_pipeline(
        q,
        request.app.state,
        mode=mode_key,
        selected_sources=selected_sources,
        fuzzy=fuzzy,
        auto_translate=auto_translate,
        size=size,
        custom_sites=custom_list,
    )


def _build_filename(prefix: str, ext: str) -> str:
    safe = prefix.replace(" ", "_")
    return f"{safe}.{ext}"


@router.get("/export.md")
async def export_literature_md(
    request: Request,
    q: str = Query(..., min_length=3),
    mode: str = Query("both"),
    sources: str = Query(""),
    fuzzy: bool = Query(True),
    auto_translate: bool = Query(True),
    size: str = Query("10"),
    custom_sites: str = Query(""),
):
    await require_auth(request)
    data = await _run_pipeline_for_export(request, q, mode, sources, fuzzy, auto_translate, size, custom_sites)
    all_sources = (data.get("meta") or {}).get("all_sources") or []
    md = build_markdown_report(q, data.get("result", ""), data.get("sources", []), all_sources)
    filename = _build_filename("literature", "md")
    return Response(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export.doc")
async def export_literature_doc(
    request: Request,
    q: str = Query(..., min_length=3),
    mode: str = Query("both"),
    sources: str = Query(""),
    fuzzy: bool = Query(True),
    auto_translate: bool = Query(True),
    size: str = Query("10"),
    custom_sites: str = Query(""),
):
    await require_auth(request)
    data = await _run_pipeline_for_export(request, q, mode, sources, fuzzy, auto_translate, size, custom_sites)
    all_sources = (data.get("meta") or {}).get("all_sources") or []
    html = build_html_report(q, data.get("result", ""), data.get("sources", []), all_sources)
    filename = _build_filename("literature", "doc")
    return Response(
        content=html,
        media_type="application/msword; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export.pdf")
async def export_literature_pdf(
    request: Request,
    q: str = Query(..., min_length=3),
    mode: str = Query("both"),
    sources: str = Query(""),
    fuzzy: bool = Query(True),
    auto_translate: bool = Query(True),
    size: str = Query("10"),
    custom_sites: str = Query(""),
):
    await require_auth(request)
    data = await _run_pipeline_for_export(request, q, mode, sources, fuzzy, auto_translate, size, custom_sites)
    all_sources = (data.get("meta") or {}).get("all_sources") or []
    html = build_html_report(q, data.get("result", ""), data.get("sources", []), all_sources)
    pdf_bytes = await html_to_pdf_bytes(html)
    filename = _build_filename("literature", "pdf")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename=\"{filename}\"'},
    )


@router.get("/export.ai.jsonl")
async def export_literature_ai_jsonl(
    request: Request,
    q: str = Query(..., min_length=3),
    mode: str = Query("both"),
    sources: str = Query(""),
    fuzzy: bool = Query(True),
    auto_translate: bool = Query(True),
    size: str = Query("10"),
    custom_sites: str = Query(""),
):
    await require_auth(request)
    data = await _run_pipeline_for_export(request, q, mode, sources, fuzzy, auto_translate, size, custom_sites)
    all_sources = (data.get("meta") or {}).get("all_sources") or []
    jsonl = build_jsonl_export(q, data.get("result", ""), data.get("sources", []), all_sources)
    filename = _build_filename("literature", "jsonl")
    return Response(
        content=jsonl,
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename=\"{filename}\"'},
    )


@router.get("/export.bib")
async def export_literature_bib(
    request: Request,
    q: str = Query(..., min_length=3),
    mode: str = Query("both"),
    sources: str = Query(""),
    fuzzy: bool = Query(True),
    auto_translate: bool = Query(True),
    size: str = Query("10"),
    custom_sites: str = Query(""),
):
    await require_auth(request)
    data = await _run_pipeline_for_export(request, q, mode, sources, fuzzy, auto_translate, size, custom_sites)
    all_sources = (data.get("meta") or {}).get("all_sources") or data.get("sources", [])
    bib = build_bibtex(all_sources)
    filename = _build_filename("literature", "bib")
    return Response(
        content=bib,
        media_type="application/x-bibtex; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename=\"{filename}\"'},
    )


@router.get("/export.ris")
async def export_literature_ris(
    request: Request,
    q: str = Query(..., min_length=3),
    mode: str = Query("both"),
    sources: str = Query(""),
    fuzzy: bool = Query(True),
    auto_translate: bool = Query(True),
    size: str = Query("10"),
    custom_sites: str = Query(""),
):
    await require_auth(request)
    data = await _run_pipeline_for_export(request, q, mode, sources, fuzzy, auto_translate, size, custom_sites)
    all_sources = (data.get("meta") or {}).get("all_sources") or data.get("sources", [])
    ris = build_ris(all_sources)
    filename = _build_filename("literature", "ris")
    return Response(
        content=ris,
        media_type="application/x-research-info-systems; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename=\"{filename}\"'},
    )
