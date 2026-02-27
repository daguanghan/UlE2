from __future__ import annotations

from typing import Any, Dict

import httpx

from app.config import get_settings


def _resolve_auth_url() -> str:
    settings = get_settings()
    if settings.supabase_auth_url:
        return settings.supabase_auth_url.rstrip("/")
    if settings.supabase_url:
        return f"{settings.supabase_url.rstrip('/')}/auth/v1"
    return ""


async def send_invite(email: str) -> Dict[str, Any]:
    settings = get_settings()
    auth_url = _resolve_auth_url()
    if not auth_url:
        raise RuntimeError("SUPABASE_URL 未配置")
    if not settings.supabase_service_role_key:
        raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY 未配置")
    payload = {"email": email}
    headers = {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
        "Content-Type": "application/json",
    }
    url = f"{auth_url}/invite"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
    if resp.status_code >= 400:
        raise RuntimeError(f"Supabase invite 失败: {resp.status_code} {resp.text}")
    return resp.json() if resp.text else {"status": "ok"}


async def create_user(email: str, password: str) -> Dict[str, Any]:
    settings = get_settings()
    auth_url = _resolve_auth_url()
    if not auth_url:
        raise RuntimeError("SUPABASE_URL 未配置")
    if not settings.supabase_service_role_key:
        raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY 未配置")
    payload = {"email": email, "password": password, "email_confirm": True}
    headers = {
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "apikey": settings.supabase_service_role_key,
        "Content-Type": "application/json",
    }
    url = f"{auth_url}/admin/users"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
    if resp.status_code >= 400:
        raise RuntimeError(f"Supabase 注册失败: {resp.status_code} {resp.text}")
    return resp.json() if resp.text else {"status": "ok"}
