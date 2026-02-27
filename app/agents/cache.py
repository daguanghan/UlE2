"""
UltraEvolve 超体网 - 智能体缓存管理
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple


class IntentCache:
    """Intent parsing cache (avoid repeated LLM calls)."""

    def __init__(self, ttl_minutes: int = 60) -> None:
        self._cache: Dict[str, Tuple[Dict[str, Any], datetime]] = {}
        self._ttl = timedelta(minutes=ttl_minutes)

    @staticmethod
    def _hash_query(query: str) -> str:
        return hashlib.md5(query.lower().strip().encode("utf-8")).hexdigest()

    def get(self, query: str) -> Optional[Dict[str, Any]]:
        key = self._hash_query(query)
        cached = self._cache.get(key)
        if not cached:
            return None
        result, ts = cached
        if datetime.now() - ts >= self._ttl:
            self._cache.pop(key, None)
            return None
        return result

    def set(self, query: str, result: Dict[str, Any]) -> None:
        key = self._hash_query(query)
        self._cache[key] = (result, datetime.now())
        if len(self._cache) > 1000:
            self._cleanup()

    def _cleanup(self) -> None:
        now = datetime.now()
        expired = [key for key, (_, ts) in self._cache.items() if now - ts >= self._ttl]
        for key in expired:
            self._cache.pop(key, None)


_INTENT_CACHE = IntentCache(ttl_minutes=60)


def get_intent_cache() -> IntentCache:
    return _INTENT_CACHE
