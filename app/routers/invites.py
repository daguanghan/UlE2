from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, EmailStr

from app.config import get_settings
from app.services.invites_store import BaseInvitesStore
from app.services.invite_codes import BaseInviteCodesStore
from app.services.supabase_admin import create_user
from app.services.mail import send_invite_request_email
from app.services.response import build_response

router = APIRouter(prefix="/v1/invites", tags=["invites"])


class InviteRequestPayload(BaseModel):
    email: EmailStr
    name: Optional[str] = ""
    organization: Optional[str] = ""
    note: Optional[str] = ""


class InviteRegisterPayload(BaseModel):
    email: EmailStr
    password: str
    code: str


def _require_admin(request: Request) -> Optional[str]:
    settings = get_settings()
    if not settings.admin_access_token:
        raise HTTPException(status_code=403, detail="ADMIN_ACCESS_TOKEN not configured")
    token = request.headers.get("X-Admin-Token") or request.query_params.get("token")
    if token != settings.admin_access_token:
        raise HTTPException(status_code=403, detail="Permission denied")
    return settings.admin_access_token


def _get_store(request: Request) -> BaseInvitesStore:
    store = getattr(request.app.state, "invites_store", None)
    if not store:
        raise HTTPException(status_code=500, detail="Invites store not initialized")
    return store


def _get_codes_store(request: Request) -> BaseInviteCodesStore:
    store = getattr(request.app.state, "invite_codes_store", None)
    if not store:
        raise HTTPException(status_code=500, detail="Invite codes not initialized")
    return store


@router.get("/config")
async def invite_config():
    settings = get_settings()
    return {
        "supabase_url": settings.supabase_url or "",
        "supabase_anon_key": settings.supabase_anon_key or "",
    }


@router.post("/request")
async def request_invite(payload: InviteRequestPayload, request: Request):
    store = _get_store(request)
    item = await store.create_request(payload.model_dump())
    email_sent = False
    try:
        email_sent = send_invite_request_email(payload.model_dump())
    except Exception:
        email_sent = False
    return build_response(
        request_payload=payload.model_dump(),
        result={
            "id": item.id,
            "email": item.email,
            "status": item.status,
            "created_at": item.created_at,
            "email_sent": email_sent,
        },
        sources=[],
        stats={},
        errors=[],
        meta={},
    )


@router.post("/register")
async def register_with_code(payload: InviteRegisterPayload, request: Request):
    codes_store = _get_codes_store(request)
    if not payload.password or len(payload.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    is_valid = await codes_store.validate(payload.code)
    if not is_valid:
        raise HTTPException(status_code=400, detail="Invalid or used invite code")
    try:
        user = await create_user(payload.email, payload.password)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    consumed = await codes_store.consume(payload.code, payload.email)
    if not consumed:
        raise HTTPException(status_code=400, detail="Invite code already used. Contact administrator")
    return build_response(
        request_payload={"email": payload.email},
        result={"status": "registered", "user": user},
        sources=[],
        stats={},
        errors=[],
        meta={},
    )


@router.get("/pending")
async def list_pending(request: Request):
    _require_admin(request)
    store = _get_store(request)
    items = await store.list_pending()
    return build_response(
        request_payload={},
        result=[item.__dict__ for item in items],
        sources=[],
        stats={},
        errors=[],
        meta={},
    )


@router.post("/{request_id}/approve")
async def approve_request(request_id: str, request: Request):
    _require_admin(request)
    store = _get_store(request)
    codes_store = _get_codes_store(request)
    item = await store.get_request(request_id)
    if not item:
        raise HTTPException(status_code=404, detail="Request not found")
    if item.status != "pending":
        raise HTTPException(status_code=400, detail="Request already processed")
    pick_mode = (request.query_params.get("pick") or "sequential").lower()
    if pick_mode not in ("sequential", "random"):
        pick_mode = "sequential"
    invite_code = await codes_store.get_available(pick_mode)
    updated = await store.mark_status(request_id, "approved", reviewer="admin")
    return build_response(
        request_payload={"id": request_id},
        result={
            **(updated.__dict__ if updated else {}),
            "invite_code": invite_code or "",
        },
        sources=[],
        stats={},
        errors=[],
        meta={},
    )


@router.post("/{request_id}/reject")
async def reject_request(request_id: str, request: Request):
    _require_admin(request)
    store = _get_store(request)
    item = await store.get_request(request_id)
    if not item:
        raise HTTPException(status_code=404, detail="申请不存在")
    if item.status != "pending":
        raise HTTPException(status_code=400, detail="申请已处理")
    updated = await store.mark_status(request_id, "rejected", reviewer="admin")
    return build_response(
        request_payload={"id": request_id},
        result=updated.__dict__ if updated else {},
        sources=[],
        stats={},
        errors=[],
        meta={},
    )
