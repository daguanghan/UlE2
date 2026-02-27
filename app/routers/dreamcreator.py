from __future__ import annotations

import base64
import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field

from app.config import get_settings
from app.services.auth_guard import require_auth
from app.services.dreamcreator_ai import (
    CATEGORY_CHOICES,
    compute_position,
    normalize_category,
    normalize_tags,
    review_idea,
)

router = APIRouter(prefix="/v1/dreamcreator", tags=["dreamcreator"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    username: str = Field(..., min_length=3, max_length=50)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)


class ProfileUpdate(BaseModel):
    username: Optional[str] = Field(default=None, max_length=50)
    avatar_url: Optional[str] = None
    bio: Optional[str] = Field(default=None, max_length=280)
    expertise: Optional[List[str]] = None


class IdeaSubmission(BaseModel):
    title: str = Field(..., min_length=1, max_length=50)
    description: str = Field(..., min_length=1, max_length=500)
    category: str = Field(..., min_length=1, max_length=50)
    tags: List[str] = Field(default_factory=list)


class IdeaUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=50)
    description: Optional[str] = Field(default=None, min_length=1, max_length=500)
    category: Optional[str] = Field(default=None, min_length=1, max_length=50)
    tags: Optional[List[str]] = None


class CommentCreate(BaseModel):
    content: str = Field(..., max_length=500)
    parent_comment_id: Optional[str] = None


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return ""


def _decode_jwt_payload(token: str) -> Dict[str, Any]:
    if not token or token.count(".") < 2:
        return {}
    payload_segment = token.split(".", 2)[1]
    padding = "=" * (-len(payload_segment) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload_segment + padding)
        return json.loads(decoded.decode("utf-8"))
    except Exception:
        return {}


def _get_user_id_from_request(request: Request) -> Optional[str]:
    token = _extract_bearer_token(request)
    payload = _decode_jwt_payload(token)
    return payload.get("sub") or payload.get("user_id") or payload.get("id")


def _get_user_email_from_request(request: Request) -> Optional[str]:
    token = _extract_bearer_token(request)
    payload = _decode_jwt_payload(token)
    return payload.get("email")


def _get_user_metadata_from_request(request: Request) -> Dict[str, Any]:
    token = _extract_bearer_token(request)
    payload = _decode_jwt_payload(token)
    return payload.get("user_metadata") or {}


def _get_store(request: Request):
    store = getattr(request.app.state, "dreamcreator_store", None)
    if not store:
        raise HTTPException(status_code=503, detail="DreamCreator store not ready")
    return store


def _format_author(user: Optional[Dict[str, Any]]) -> str:
    if not user:
        return "@unknown"
    username = user.get("username") or ""
    if username:
        return f"@{username}"
    return "@unknown"


_CATEGORY_TYPE_MAP = {
    "academic": "blue",
    "engineering": "green",
    "interdisciplinary": "purple",
    "social": "orange",
}


def _resolve_node_type(idea: Dict[str, Any]) -> str:
    node_type = idea.get("node_type")
    if node_type in {"blue", "green", "purple", "orange"}:
        return node_type
    category = (idea.get("category") or "").strip().lower()
    for key, value in _CATEGORY_TYPE_MAP.items():
        if key in category:
            return value
    return "blue"


def _build_fallback_edges(nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    edges: List[Dict[str, Any]] = []
    if len(nodes) < 2:
        return edges
    for i in range(len(nodes)):
        for j in range(i + 1, min(i + 3, len(nodes))):
            edges.append(
                {
                    "from": nodes[i]["id"],
                    "to": nodes[j]["id"],
                    "type": "complements",
                    "strength": 0.45,
                }
            )
    return edges


def _sanitize_tags(tags: List[str]) -> List[str]:
    return normalize_tags(tags)


def _sanitize_profile_updates(update: ProfileUpdate) -> Dict[str, Any]:
    data = update.model_dump(exclude_unset=True)
    if "username" in data and data["username"]:
        data["username"] = data["username"].strip()
    if "expertise" in data and data["expertise"] is not None:
        data["expertise"] = [item.strip() for item in data["expertise"] if item and item.strip()]
    return data


async def _get_user_context(request: Request) -> Dict[str, Any]:
    await require_auth(request)
    user_id = _get_user_id_from_request(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Missing user id")
    email = _get_user_email_from_request(request)
    user_metadata = _get_user_metadata_from_request(request)
    username = user_metadata.get("username") or user_metadata.get("nickname")
    store = _get_store(request)
    user = await store.upsert_user(user_id, email, username)
    return {"user_id": user_id, "user": user}


async def _connect_related_ideas(store: Any, new_idea: Dict[str, Any]) -> None:
    candidates = await store.list_ideas(status="active", limit=120, offset=0)
    tags = set(new_idea.get("tags", []))
    links = []
    for idea in candidates:
        if idea["id"] == new_idea["id"]:
            continue
        score = 0.0
        if idea.get("category") and idea.get("category") == new_idea.get("category"):
            score += 0.3
        shared = tags.intersection(set(idea.get("tags", [])))
        if shared:
            score += min(0.6, 0.15 * len(shared))
        if score <= 0:
            continue
        links.append((score, idea["id"]))
    links.sort(reverse=True)
    for score, target_id in links[:6]:
        await store.add_connection(
            {
                "id": uuid4().hex,
                "from_idea_id": new_idea["id"],
                "to_idea_id": target_id,
                "relationship_type": "complements",
                "strength": round(0.4 + score, 2),
            }
        )


@router.post("/auth/register")
async def register_user(request: Request, body: RegisterRequest):
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Supabase auth not configured")
    payload = {"email": body.email, "password": body.password, "data": {"username": body.username}}
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/signup"
    headers = {
        "apikey": settings.supabase_anon_key,
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
    if resp.status_code >= 400:
        detail = resp.json().get("msg") if resp.headers.get("content-type", "").startswith("application/json") else None
        raise HTTPException(status_code=resp.status_code, detail=detail or "Registration failed")
    data = resp.json()
    user_info = data.get("user") or {}
    user_id = user_info.get("id")
    if user_id:
        store = _get_store(request)
        await store.upsert_user(user_id, body.email, body.username)
    return {"success": True, "data": data}


@router.post("/auth/login")
async def login_user(body: LoginRequest):
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="Supabase auth not configured")
    payload = {"email": body.email, "password": body.password}
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/token?grant_type=password"
    headers = {
        "apikey": settings.supabase_anon_key,
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
    if resp.status_code >= 400:
        detail = resp.json().get("msg") if resp.headers.get("content-type", "").startswith("application/json") else None
        raise HTTPException(status_code=resp.status_code, detail=detail or "Login failed")
    return {"success": True, "data": resp.json()}


@router.post("/auth/logout")
async def logout_user(request: Request):
    await require_auth(request)
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        return {"success": True}
    token = _extract_bearer_token(request)
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/logout"
    headers = {
        "apikey": settings.supabase_anon_key,
        "Authorization": f"Bearer {token}",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        await client.post(url, headers=headers)
    return {"success": True}


@router.get("/auth/me")
async def get_me(request: Request):
    await require_auth(request)
    user_id = _get_user_id_from_request(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Missing user id")
    email = _get_user_email_from_request(request)
    username = _get_user_metadata_from_request(request).get("username")
    store = _get_store(request)
    user = await store.upsert_user(user_id, email, username)
    return {"success": True, "user": user}


@router.patch("/users/me")
async def update_profile(request: Request, body: ProfileUpdate):
    ctx = await _get_user_context(request)
    store = _get_store(request)
    updates = _sanitize_profile_updates(body)
    user = await store.update_user_profile(ctx["user_id"], updates)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True, "user": user}


@router.post("/ideas")
async def submit_idea(request: Request, body: IdeaSubmission):
    ctx = await _get_user_context(request)
    store = _get_store(request)

    tags = _sanitize_tags(body.tags)
    category = normalize_category(body.category)
    title = body.title.strip()
    description = body.description.strip()
    if not title or not description:
        raise HTTPException(status_code=400, detail="Title and description are required")

    ai_result = await review_idea(
        title=title,
        description=description,
        category=category,
        tags=tags,
        llm_client=request.app.state.llm,
    )

    total_count = await store.count_ideas()
    position = compute_position(total_count, total_count + 1, ai_result.get("category") or category)

    now = datetime.utcnow().isoformat()
    idea_payload = {
        "id": uuid4().hex,
        "user_id": ctx["user_id"],
        "title": title,
        "description": description,
        "category": ai_result.get("category") or category,
        "tags": tags,
        "ai_verdict": ai_result.get("verdict"),
        "ai_scores": ai_result.get("scores"),
        "ai_total_score": ai_result.get("total_score"),
        "ai_reasoning": ai_result.get("reasoning"),
        "ai_suggestions": ai_result.get("suggestions"),
        "node_type": ai_result.get("node_color"),
        "parent_node_id": None,
        "position_x": position["x"],
        "position_y": position["y"],
        "position_z": position["z"],
        "view_count": 0,
        "like_count": 0,
        "comment_count": 0,
        "status": "active" if ai_result.get("verdict") == "approved" else "pending",
        "created_at": now,
        "updated_at": now,
    }

    idea = await store.create_idea(idea_payload)
    if ai_result.get("verdict") == "approved":
        await _connect_related_ideas(store, idea)

    approved_delta = 1 if ai_result.get("verdict") == "approved" else 0
    score_delta = float(ai_result.get("total_score") or 0.0) / (10.0 if approved_delta else 20.0)
    await store.increment_user_counts(ctx["user_id"], 1, approved_delta, score_delta)

    return {
        "success": True,
        "idea_id": idea["id"],
        "verdict": ai_result.get("verdict"),
        "score": ai_result.get("total_score"),
        "message": "Approved" if ai_result.get("verdict") == "approved" else "Under review",
    }


@router.get("/ideas")
async def list_ideas(request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    store = _get_store(request)
    return await store.list_ideas(status="active", limit=limit, offset=offset)


@router.get("/ideas/{idea_id}")
async def get_idea(request: Request, idea_id: str):
    store = _get_store(request)
    idea = await store.get_idea(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found")
    user = await store.get_user(idea["user_id"])
    idea["author"] = _format_author(user)
    return idea


@router.put("/ideas/{idea_id}")
async def update_idea(request: Request, idea_id: str, body: IdeaUpdate):
    ctx = await _get_user_context(request)
    store = _get_store(request)
    updates = body.model_dump(exclude_unset=True)
    if "title" in updates and updates["title"] is not None:
        updates["title"] = updates["title"].strip()
        if not updates["title"]:
            raise HTTPException(status_code=400, detail="Title cannot be empty")
    if "description" in updates and updates["description"] is not None:
        updates["description"] = updates["description"].strip()
        if not updates["description"]:
            raise HTTPException(status_code=400, detail="Description cannot be empty")
    if "tags" in updates:
        updates["tags"] = _sanitize_tags(updates.get("tags") or [])
    if "category" in updates and updates["category"]:
        updates["category"] = normalize_category(updates["category"])
    idea = await store.update_idea(idea_id, ctx["user_id"], updates)
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found or not owned")
    return idea


@router.delete("/ideas/{idea_id}")
async def delete_idea(request: Request, idea_id: str):
    ctx = await _get_user_context(request)
    store = _get_store(request)
    idea = await store.archive_idea(idea_id, ctx["user_id"])
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found or not owned")
    return {"success": True}


@router.post("/ideas/{idea_id}/like")
async def like_idea(request: Request, idea_id: str):
    ctx = await _get_user_context(request)
    store = _get_store(request)
    idea = await store.get_idea(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found")
    inserted = await store.add_like(idea_id, ctx["user_id"])
    return {"success": True, "liked": inserted}


@router.get("/ideas/{idea_id}/comments")
async def list_comments(request: Request, idea_id: str):
    store = _get_store(request)
    idea = await store.get_idea(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found")
    comments = await store.list_comments(idea_id)
    return {"success": True, "comments": comments}


@router.post("/ideas/{idea_id}/comments")
async def create_comment(request: Request, idea_id: str, body: CommentCreate):
    ctx = await _get_user_context(request)
    store = _get_store(request)
    idea = await store.get_idea(idea_id)
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found")
    payload = {
        "id": uuid4().hex,
        "user_id": ctx["user_id"],
        "content": body.content.strip(),
        "parent_comment_id": body.parent_comment_id,
    }
    comment = await store.add_comment(idea_id, payload)
    return {"success": True, "comment": comment}


@router.get("/graph")
async def get_graph_data(request: Request, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    store = _get_store(request)
    ideas = await store.list_ideas(status="active", limit=limit, offset=offset)
    connections = await store.list_connections()
    user_ids = {idea["user_id"] for idea in ideas}
    users = {user_id: await store.get_user(user_id) for user_id in user_ids}

    nodes = []
    for idea in ideas:
        nodes.append(
            {
                "id": idea["id"],
                "label": idea["title"],
                "description": idea["description"],
                "type": _resolve_node_type(idea),
                "category": idea["category"],
                "position": {
                    "x": idea["position_x"],
                    "y": idea["position_y"],
                    "z": idea["position_z"],
                },
                "score": idea["ai_total_score"],
                "author": _format_author(users.get(idea["user_id"])),
                "created_at": idea.get("created_at"),
                "tags": idea.get("tags", []),
                "stats": {
                    "views": idea.get("view_count", 0),
                    "likes": idea.get("like_count", 0),
                    "comments": idea.get("comment_count", 0),
                },
                "ai_scores": idea.get("ai_scores"),
            }
        )

    categories = _category_distribution(ideas)
    edges = connections or _build_fallback_edges(nodes)

    return {
        "nodes": nodes,
        "edges": edges,
        "stats": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "categories": categories,
        },
    }


@router.get("/graph/stats")
async def get_graph_stats(request: Request):
    store = _get_store(request)
    total = await store.count_ideas(status="active")
    pending = await store.count_ideas(status="pending")
    return {
        "total_active": total,
        "total_pending": pending,
    }


@router.get("/graph/categories")
async def get_graph_categories(request: Request):
    store = _get_store(request)
    ideas = await store.list_ideas(status="active", limit=500, offset=0)
    return {"categories": _category_distribution(ideas), "choices": CATEGORY_CHOICES}


@router.get("/users/{user_id}")
async def get_user(request: Request, user_id: str):
    store = _get_store(request)
    user = await store.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/users/{user_id}/ideas")
async def list_user_ideas(
    request: Request, user_id: str, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)
):
    store = _get_store(request)
    ideas = await store.list_ideas(user_id=user_id, limit=limit, offset=offset)
    return {"ideas": ideas}


@router.get("/leaderboard")
async def leaderboard(request: Request, limit: int = Query(20, ge=1, le=100)):
    store = _get_store(request)
    users = await store.list_leaderboard(limit)
    return {"leaders": users}


def _category_distribution(ideas: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for idea in ideas:
        category = idea.get("category") or "Other"
        counts[category] = counts.get(category, 0) + 1
    return counts
