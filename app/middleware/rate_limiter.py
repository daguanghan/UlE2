"""
UltraEvolve 超体网 - API 限流中间件
"""
from __future__ import annotations

import time
from typing import Dict, List

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware


class RateLimiter(BaseHTTPMiddleware):
    """简单内存限流器"""

    def __init__(self, app, requests_per_minute: int = 60):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests: Dict[str, List[float]] = {}

    async def dispatch(self, request: Request, call_next):
        client_id = request.client.host if request.client else "unknown"
        if request.url.path.startswith("/health"):
            return await call_next(request)

        now = time.time()
        cutoff = now - 60
        history = self.requests.get(client_id, [])
        history = [ts for ts in history if ts > cutoff]

        if len(history) >= self.requests_per_minute:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded: {self.requests_per_minute} requests/minute",
            )

        history.append(now)
        self.requests[client_id] = history
        return await call_next(request)
