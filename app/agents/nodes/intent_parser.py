"""
UltraEvolve 超体网 - 意图解析节点（阶段1）
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.agents.cache import get_intent_cache
from app.agents.state import AgentState, RunStatus


_KEYWORDS_MAP: Dict[str, List[str]] = {
    "literature": ["literature", "paper", "research", "academic", "survey", "review"],
    "jobs": ["job", "career", "faculty", "position", "professor", "hiring"],
    "patents": ["patent", "invention", "ip", "intellectual property"],
    "roadmap": ["roadmap", "plan", "strategy", "timeline", "milestone"],
    "pkg": ["knowledge base", "P-KG", "architecture", "documentation", "platform"],
}


class IntentSchema(BaseModel):
    """Structured intent output"""

    primary_intent: str = Field(description="Primary intent type")
    tools: List[str] = Field(description="List of tools to invoke")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence 0-1")
    reasoning: str = Field(description="Reasoning for tool selection")
    query_rewrite: str = Field(description="Optimized query")


_FEW_SHOT = """
User: Find latest papers on AI chips
Output: {"primary_intent": "literature_search", "tools": ["literature"], "confidence": 0.95, "reasoning": "Explicitly mentioned papers", "query_rewrite": "AI chip latest papers"}

User: I want to transition to semiconductor industry
Output: {"primary_intent": "multi_task", "tools": ["jobs", "literature", "roadmap"], "confidence": 0.85, "reasoning": "Career transition needs jobs + research + roadmap", "query_rewrite": "semiconductor career transition"}

User: Analyze AI chip patent landscape and plan technology roadmap
Output: {"primary_intent": "multi_task", "tools": ["patents", "roadmap"], "confidence": 0.92, "reasoning": "Involves patent analysis and roadmap planning", "query_rewrite": "AI chip patent landscape roadmap"}
"""


def _extract_json(text: str) -> Optional[dict]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None


def _validate_intent(payload: dict) -> Optional[IntentSchema]:
    try:
        if hasattr(IntentSchema, "model_validate"):
            return IntentSchema.model_validate(payload)  # type: ignore[attr-defined]
        return IntentSchema.parse_obj(payload)
    except Exception:
        return None


def _fallback_intent(query: str) -> Dict[str, List[str]]:
    query_lower = query.lower()
    selected: List[str] = []
    for tool_name, keywords in _KEYWORDS_MAP.items():
        if any(keyword in query_lower for keyword in keywords):
            selected.append(tool_name)
    if not selected:
        selected = ["literature"]
    return {"selected": selected}


async def parse_intents_batch(queries: List[str], app_state) -> List[Dict[str, Any]]:
    """Batch parse intents (to reduce LLM calls)."""
    cache = get_intent_cache()
    results: List[Dict[str, Any]] = []
    pending: List[str] = []

    for query in queries:
        cached = cache.get(query)
        if cached:
            results.append(cached)
        else:
            results.append({})
            pending.append(query)

    if not pending:
        return results

    llm_client = getattr(app_state, "llm", None) if app_state else None
    completion = llm_client.get("completion") if llm_client else None
    if not completion:
        for idx, query in enumerate(queries):
            if results[idx]:
                continue
            fallback = _fallback_intent(query)
            results[idx] = {
                "intent": f"Detected query types: {', '.join(fallback['selected'])}",
                "tools": fallback["selected"],
                "metadata": {"confidence": 0.0, "reasoning": "fallback", "query_rewrite": query},
            }
        return results

    prompt = (
        "You are UltraEvolve intent understanding expert.\n"
        "Please identify intents for the following queries, output JSON array.\n"
        "Each item contains: query, intent, tools, confidence, reasoning, query_rewrite.\n\n"
        + "\n".join([f"{idx + 1}. {q}" for idx, q in enumerate(pending)])
    )

    try:
        response = await completion(
            messages=[
                {"role": "system", "content": "Output JSON array only, no explanation."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        content = response["choices"][0]["message"]["content"]
        parsed = None
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\\[.*\\]", content, flags=re.S)
            if match:
                parsed = json.loads(match.group(0))
        if not isinstance(parsed, list):
            parsed = []
    except Exception:
        parsed = []

    parsed_map: Dict[str, Dict[str, Any]] = {}
    for item in parsed or []:
        if not isinstance(item, dict):
            continue
        q = item.get("query")
        if not q:
            continue
        tools = [tool for tool in item.get("tools", []) if tool in _KEYWORDS_MAP]
        parsed_map[q] = {
            "intent": item.get("intent"),
            "tools": tools or _fallback_intent(q)["selected"],
            "metadata": {
                "confidence": item.get("confidence", 0.0),
                "reasoning": item.get("reasoning", ""),
                "query_rewrite": item.get("query_rewrite", q),
            },
        }

    for idx, query in enumerate(queries):
        if results[idx]:
            continue
        if query in parsed_map:
            results[idx] = parsed_map[query]
        else:
            fallback = _fallback_intent(query)
            results[idx] = {
                "intent": f"Detected query types: {', '.join(fallback['selected'])}",
                "tools": fallback["selected"],
                "metadata": {"confidence": 0.0, "reasoning": "fallback", "query_rewrite": query},
            }
        cache.set(
            query,
            {
                "intent": results[idx].get("intent"),
                "tools": results[idx].get("tools", []),
                "metadata": results[idx].get("metadata", {}),
            },
        )

    return results


async def parse_intent(state: AgentState, app_state) -> AgentState:
    """Parse user intent, prefer LLM, fallback to keyword matching."""
    query = state.get("query", "").strip()
    selected: List[str] = []
    metadata = {
        "confidence": 0.0,
        "reasoning": "",
        "query_rewrite": query,
    }

    cache = get_intent_cache()
    cached = cache.get(query) if query else None
    if cached:
        state["intent"] = cached.get("intent") or state.get("intent")
        state["selected_tools"] = cached.get("tools", [])
        state["tool_calls"] = []
        state["current_step"] = 0
        state["metadata"] = cached.get("metadata") or {}
        state["status"] = RunStatus.RUNNING
        return state

    llm_client = getattr(app_state, "llm", None) if app_state else None
    completion = llm_client.get("completion") if llm_client else None

    if completion and query:
        prompt = (
            "You are UltraEvolve intent understanding expert.\n\n"
            "Available tools: literature, jobs, patents, roadmap, pkg.\n"
            "Output strict JSON.\n\n"
            "Examples:\n"
            f"{_FEW_SHOT}\n"
            f"User: {query}\n"
            Output:
        )
        try:
            response = await completion(
                messages=[
                    {"role": "system", "content": "Output JSON only, no explanation."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
            )
            content = response["choices"][0]["message"]["content"]
            payload = _extract_json(content)
            parsed = _validate_intent(payload or {})
            if parsed:
                selected = [tool for tool in parsed.tools if tool in _KEYWORDS_MAP]
                metadata = {
                    "confidence": parsed.confidence,
                    "reasoning": parsed.reasoning,
                    "query_rewrite": parsed.query_rewrite or query,
                }
                state["intent"] = parsed.primary_intent
        except Exception:
            selected = []

    if not selected:
        fallback = _fallback_intent(query)
        selected = fallback["selected"]
        if not state.get("intent"):
            state["intent"] = f"Detected query types: {', '.join(selected)}"

    state["selected_tools"] = selected
    state["tool_calls"] = []
    state["current_step"] = 0
    state["metadata"] = metadata
    state["status"] = RunStatus.RUNNING
    cache.set(
        query,
        {
            "intent": state.get("intent"),
            "tools": selected,
            "metadata": metadata,
        },
    )
    return state
