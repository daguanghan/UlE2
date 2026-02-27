from __future__ import annotations

from fastapi import HTTPException, Request
import httpx

from app.config import get_settings


async def require_auth(request: Request) -> None:
    settings = get_settings()
    if not settings.require_auth:
        return
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(status_code=503, detail="认证未配置")
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="需要登录")
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="需要登录")
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": settings.supabase_anon_key,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="认证服务不可用")
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="登录已失效")
