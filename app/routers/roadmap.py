from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.services.response import build_response
from app.services.roadmap_pipeline import run_roadmap_pipeline

router = APIRouter(prefix="/v1/roadmap", tags=["roadmap"])


@router.post("/generate")
async def generate_roadmap(request: Request, body: dict):
    idea = body.get("idea") if body else None
    if not idea:
        raise HTTPException(status_code=400, detail="Idea is required")
    data = await run_roadmap_pipeline(idea, request.app.state)
    result = dict(data.get("result") or {})
    result["progress"] = data.get("progress", [])
    return build_response(
        request_payload={"idea": idea},
        result=result,
        sources=data.get("sources", []),
        stats=data.get("stats", {}),
        errors=data.get("errors", []),
        meta=data.get("meta", {}),
    )
