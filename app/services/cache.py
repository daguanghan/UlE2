from __future__ import annotations

import time
from typing import Any, Dict, Optional


class SimpleTTLCache:
    def __init__(self, ttl_seconds: int = 600, max_size: int = 128):
        self.ttl = ttl_seconds
        self.max_size = max_size
        self.store: Dict[str, Any] = {}
        self.expiry: Dict[str, float] = {}

    def get(self, key: str) -> Optional[Any]:
        now = time.time()
        if key in self.store and self.expiry.get(key, 0) > now:
            return self.store[key]
        self.store.pop(key, None)
        self.expiry.pop(key, None)
        return None

    def set(self, key: str, value: Any):
        if len(self.store) >= self.max_size:
            # 简单淘汰：移除一个最早的键
            oldest_key = next(iter(self.store))
            self.store.pop(oldest_key, None)
            self.expiry.pop(oldest_key, None)
        self.store[key] = value
        self.expiry[key] = time.time() + self.ttl
