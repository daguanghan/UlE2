from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.services.patents_pipeline import run_patent_evaluate, run_patent_search
from app.services.response import build_response

router = APIRouter(prefix="/v1/patents", tags=["patents"])


@router.get("/search")
async def search_patents(request: Request, q: str = Query(..., min_length=2, description="关键词或想法")):
    if not q.strip():
        raise HTTPException(status_code=400, detail="Query is required")
    data = await run_patent_search(q, request.app.state)
    result = {
        "markdown": data.get("result", ""),
        "patents": data.get("patents", []),
        "disclaimer": "Results for informational purposes only. Not legal advice.",
    }
    return build_response(
        request_payload={"query": q},
        result=result,
        sources=data.get("sources", []),
        stats=data.get("stats", {}),
        errors=data.get("errors", []),
        meta=data.get("meta", {}),
    )


@router.post("/evaluate")
async def evaluate_patent(request: Request, body: dict):
    idea = body.get("idea") if body else None
    if not idea:
        raise HTTPException(status_code=400, detail="Idea is required")
    data = await run_patent_evaluate(idea, request.app.state)
    result = {
        "markdown": data.get("analysis", ""),
        "disclaimer": "Not legal advice. Consult a professional attorney.",
    }
    return build_response(
        request_payload={"idea": idea},
        result=result,
        sources=data.get("sources", []),
        stats=data.get("stats", {}),
        errors=data.get("errors", []),
        meta=data.get("meta", {}),
    )
