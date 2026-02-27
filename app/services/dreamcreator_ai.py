from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional, Tuple

CATEGORY_CHOICES = [
    "AI",
    "Quantum",
    "Biotech",
    "Materials",
    "Energy",
    "Space",
    "Other",
]

CATEGORY_OFFSETS: Dict[str, Tuple[float, float, float]] = {
    "AI": (6.0, 1.0, 2.0),
    "Quantum": (-6.0, 1.5, 2.0),
    "Biotech": (2.5, -2.0, -5.0),
    "Materials": (-3.0, -2.5, -4.0),
    "Energy": (4.0, 3.0, -1.0),
    "Space": (-4.0, 3.0, 1.0),
    "Other": (0.0, 0.0, 0.0),
}

NODE_COLOR_KEYS = {"blue", "green", "purple", "orange"}


def normalize_category(value: str) -> str:
    if not value:
        return "Other"
    for choice in CATEGORY_CHOICES:
        if value.strip().lower() == choice.lower():
            return choice
    return "Other"


def normalize_tags(tags: Optional[List[str]]) -> List[str]:
    if not tags:
        return []
    cleaned = []
    for tag in tags:
        if not tag:
            continue
        trimmed = tag.strip()
        if trimmed and trimmed not in cleaned:
            cleaned.append(trimmed)
        if len(cleaned) >= 5:
            break
    return cleaned


def clamp_score(value: Any) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(100.0, score))


def compute_total_score(scores: Dict[str, Any]) -> float:
    keys = ["innovation", "feasibility", "impact", "relevance", "foresight"]
    values = [clamp_score(scores.get(k)) for k in keys]
    if not values:
        return 0.0
    return round(sum(values) / len(values), 1)


def verdict_from_score(total_score: float) -> str:
    if total_score >= 75.0:
        return "approved"
    if total_score >= 60.0:
        return "pending"
    return "rejected"


def guess_node_color(category: str, tags: List[str], description: str) -> str:
    tokens = " ".join(tags + [description]).lower()
    if any(word in tokens for word in ["ethic", "policy", "society", "governance", "regulation"]):
        return "orange"
    if any(word in tokens for word in ["platform", "product", "prototype", "system", "engineer"]):
        return "green"
    if any(word in tokens for word in ["interdisciplinary", "fusion", "hybrid", "cross-domain"]):
        return "purple"
    if category in {"Materials", "Biotech"}:
        return "green"
    return "blue"


def build_prompt(title: str, description: str, category: str, tags: List[str]) -> str:
    return (
        "You are an expert reviewer for UltraEvolve DreamCreator Hub. Evaluate this idea:\n\n"
        f"Idea Title: {title}\n"
        f"Description: {description}\n"
        f"Category: {category}\n"
        f"Tags: {', '.join(tags)}\n\n"
        "Score each dimension from 0-100:\n"
        "1. Innovation\n"
        "2. Feasibility\n"
        "3. Impact\n"
        "4. Relevance\n"
        "5. Foresight\n\n"
        "Return strict JSON only:\n"
        "{\n"
        "  \"scores\": {\"innovation\": 85, \"feasibility\": 70, \"impact\": 90, \"relevance\": 75, \"foresight\": 88},\n"
        "  \"total_score\": 81.6,\n"
        "  \"verdict\": \"approved|pending|rejected\",\n"
        "  \"category\": \"Major node name\",\n"
        "  \"subcategory\": \"Sub node name\",\n"
        "  \"node_color\": \"blue|green|purple|orange\",\n"
        "  \"reasoning\": \"Detailed evaluation\",\n"
        "  \"suggestions\": \"Improvement tips if any\"\n"
        "}\n\n"
        "Scoring rules: total >= 75 approved, 60-74 pending, < 60 rejected."
    )


def _extract_json_block(text: str) -> Optional[str]:
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    return text[start : end + 1]


def _normalize_review_payload(payload: Dict[str, Any], fallback: Dict[str, Any]) -> Dict[str, Any]:
    scores = payload.get("scores") or {}
    normalized_scores = {
        "innovation": clamp_score(scores.get("innovation")),
        "feasibility": clamp_score(scores.get("feasibility")),
        "impact": clamp_score(scores.get("impact")),
        "relevance": clamp_score(scores.get("relevance")),
        "foresight": clamp_score(scores.get("foresight")),
    }
    total_score = clamp_score(payload.get("total_score"))
    if total_score <= 0:
        total_score = compute_total_score(normalized_scores)
    verdict = payload.get("verdict") or verdict_from_score(total_score)
    verdict = verdict if verdict in {"approved", "pending", "rejected"} else verdict_from_score(total_score)
    category = payload.get("category") or fallback.get("category") or "Other"
    subcategory = payload.get("subcategory") or fallback.get("subcategory") or ""
    node_color = payload.get("node_color") or fallback.get("node_color") or "blue"
    if node_color not in NODE_COLOR_KEYS:
        node_color = fallback.get("node_color") or "blue"
    reasoning = payload.get("reasoning") or fallback.get("reasoning") or ""
    suggestions = payload.get("suggestions") or fallback.get("suggestions") or ""

    return {
        "scores": normalized_scores,
        "total_score": total_score,
        "verdict": verdict,
        "category": category,
        "subcategory": subcategory,
        "node_color": node_color,
        "reasoning": reasoning,
        "suggestions": suggestions,
    }


def fallback_review(title: str, description: str, category: str, tags: List[str]) -> Dict[str, Any]:
    fallback_scores = {
        "innovation": 68.0,
        "feasibility": 62.0,
        "impact": 70.0,
        "relevance": 65.0,
        "foresight": 66.0,
    }
    total_score = compute_total_score(fallback_scores)
    node_color = guess_node_color(category, tags, description)
    return {
        "scores": fallback_scores,
        "total_score": total_score,
        "verdict": verdict_from_score(total_score),
        "category": category,
        "subcategory": "",
        "node_color": node_color,
        "reasoning": "Automated fallback review (LLM not configured).",
        "suggestions": "Provide more detail on technical feasibility and impact scope.",
    }


async def review_idea(
    title: str,
    description: str,
    category: str,
    tags: List[str],
    llm_client: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    base_category = normalize_category(category)
    clean_tags = normalize_tags(tags)
    fallback = fallback_review(title, description, base_category, clean_tags)
    if not llm_client:
        return fallback

    prompt = build_prompt(title, description, base_category, clean_tags)
    try:
        response = await llm_client["completion"](
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content if response.choices else ""
    except Exception:
        return fallback

    try:
        payload = json.loads(content)
    except Exception:
        json_block = _extract_json_block(content or "")
        if not json_block:
            return fallback
        try:
            payload = json.loads(json_block)
        except Exception:
            return fallback

    return _normalize_review_payload(payload, fallback)


def fibonacci_sphere_point(index: int, total: int, radius: float) -> Tuple[float, float, float]:
    if total <= 1:
        return (0.0, 0.0, radius)
    offset = 2.0 / total
    increment = math.pi * (3.0 - math.sqrt(5.0))
    y = ((index * offset) - 1) + (offset / 2.0)
    r = math.sqrt(max(0.0, 1 - y * y))
    phi = (index % total) * increment
    x = math.cos(phi) * r
    z = math.sin(phi) * r
    return (x * radius, y * radius, z * radius)


def compute_position(index: int, total: int, category: str) -> Dict[str, float]:
    safe_total = max(total, 8)
    radius = 18.0 + (safe_total % 6)
    x, y, z = fibonacci_sphere_point(index, safe_total, radius)
    offset = CATEGORY_OFFSETS.get(normalize_category(category), (0.0, 0.0, 0.0))
    return {
        "x": x + offset[0],
        "y": y + offset[1],
        "z": z + offset[2],
    }
