from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class SearchProvider:
    name: str
    api_key: Optional[str]
    base_url: Optional[str] = None
    rate_limit_rps: float = 1.0
    enabled: bool = True


@dataclass
class RerankProvider:
    name: str
    api_key: Optional[str]
    model: Optional[str] = None
    enabled: bool = True


@dataclass
class LLMProvider:
    name: str
    api_key: Optional[str]
    model: Optional[str]
    enabled: bool = True


@dataclass
class ProviderRegistry:
    search: Dict[str, SearchProvider]
    rerank: Dict[str, RerankProvider]
    llm: Dict[str, LLMProvider]


def load_provider_registry() -> ProviderRegistry:
    """Construct provider registry from environment variables for easy replacement/canary."""
    search = {
        "tavily": SearchProvider(
            name="tavily",
            api_key=os.environ.get("TAVILY_API_KEY"),
            base_url=os.environ.get("TAVILY_BASE_URL"),
            rate_limit_rps=0.5,
            enabled=os.environ.get("FEATURE_SEARCH_TAVILY", "true").lower() == "true",
        ),
        "serpapi": SearchProvider(
            name="serpapi",
            api_key=os.environ.get("SERPAPI_API_KEY"),
            base_url="https://serpapi.com/search",
            rate_limit_rps=0.5,
            enabled=os.environ.get("FEATURE_SEARCH_SERPAPI", "false").lower() == "true",
        ),
        "bing": SearchProvider(
            name="bing",
            api_key=os.environ.get("BING_API_KEY"),
            base_url=os.environ.get("BING_ENDPOINT"),
            rate_limit_rps=0.5,
            enabled=os.environ.get("FEATURE_SEARCH_BING", "false").lower() == "true",
        ),
    }

    rerank = {
        "cohere": RerankProvider(
            name="cohere",
            api_key=os.environ.get("COHERE_API_KEY"),
            model=os.environ.get("COHERE_RERANK_MODEL", "rerank-english-v3.0"),
            enabled=os.environ.get("FEATURE_RERANK_COHERE", "true").lower() == "true",
        )
    }

    llm = {
        "openai": LLMProvider(
            name="openai",
            api_key=os.environ.get("OPENAI_API_KEY"),
            model=os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
            enabled=True,
        )
    }

    return ProviderRegistry(search=search, rerank=rerank, llm=llm)
