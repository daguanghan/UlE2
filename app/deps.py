from __future__ import annotations

import asyncio
import os
from functools import lru_cache
from typing import Any, Optional

import litellm
from crawl4ai import AsyncWebCrawler
from langfuse import Langfuse
from app.services.cache import SimpleTTLCache

try:
    import asyncpg
except Exception:  # pragma: no cover
    asyncpg = None  # type: ignore

from app.config import get_settings


@lru_cache(maxsize=1)
def get_llm_client():
    settings = get_settings()
    if not settings.litellm_api_key:
        return None
    litellm.api_key = settings.litellm_api_key
    model = settings.litellm_model

    async def completions(messages: Any, **kwargs: Any):
        return await litellm.acompletion(model=model, messages=messages, **kwargs)

    async def embeddings(texts: Any, **kwargs: Any):
        return await litellm.aembedding(model="text-embedding-3-small", input=texts, **kwargs)

    return {"completion": completions, "embedding": embeddings, "model": model}


@lru_cache(maxsize=1)
def get_langfuse() -> Optional[Langfuse]:
    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        host=settings.langfuse_host,
    )


async def get_pg_pool():
    settings = get_settings()
    if not settings.database_url or asyncpg is None:
        return None
    try:
        return await asyncpg.create_pool(settings.database_url, min_size=1, max_size=5)
    except Exception:
        return None


@lru_cache(maxsize=1)
def get_crawler():
    return AsyncWebCrawler(browser_type="chromium", headless=True)


@lru_cache(maxsize=1)
def get_cache():
    return SimpleTTLCache(ttl_seconds=600, max_size=128)
