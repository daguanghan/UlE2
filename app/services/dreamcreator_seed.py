from __future__ import annotations

from typing import Any, Dict, List
from uuid import uuid4
from datetime import datetime

SAMPLE_IDEAS: List[Dict[str, Any]] = [
    {
        "title": "AI-driven bridge integrity detection",
        "description": "Computer vision pipeline to detect bridge cracks with 95% precision.",
        "category": "academic",
        "user_id": "demo_user_001",
        "username": "BridgeLab",
        "status": "active",
        "ai_score": 92.0,
        "ai_scores": {
            "innovation": 90,
            "feasibility": 95,
            "impact": 88,
            "relevance": 91,
            "foresight": 85,
        },
        "tags": ["computer vision", "civil", "deep learning"],
        "position": {"x": 15, "y": 5, "z": 10},
        "node_type": "blue",
    },
    {
        "title": "Quantum entanglement communication lattice",
        "description": "Entanglement-based secure communication network for tamper-proof transfer.",
        "category": "academic",
        "user_id": "demo_user_002",
        "username": "QLab",
        "status": "active",
        "ai_score": 88.0,
        "ai_scores": {
            "innovation": 95,
            "feasibility": 70,
            "impact": 98,
            "relevance": 85,
            "foresight": 92,
        },
        "tags": ["quantum", "communication", "cryptography"],
        "position": {"x": 12, "y": -8, "z": 15},
        "node_type": "blue",
    },
    {
        "title": "Carbon nanotube supercapacitor grid",
        "description": "Graphene nanotube composite boosts energy density 3x with minute recharge.",
        "category": "engineering",
        "user_id": "demo_user_003",
        "username": "NanoForge",
        "status": "active",
        "ai_score": 85.0,
        "ai_scores": {
            "innovation": 88,
            "feasibility": 82,
            "impact": 90,
            "relevance": 87,
            "foresight": 78,
        },
        "tags": ["materials", "energy storage", "nanotech"],
        "position": {"x": -10, "y": 12, "z": -5},
        "node_type": "green",
    },
    {
        "title": "City air quality forecasting mesh",
        "description": "Forecasts pollution 48 hours ahead by fusing meteo and traffic data.",
        "category": "engineering",
        "user_id": "demo_user_004",
        "username": "Atmos",
        "status": "active",
        "ai_score": 79.0,
        "ai_scores": {
            "innovation": 75,
            "feasibility": 90,
            "impact": 85,
            "relevance": 88,
            "foresight": 72,
        },
        "tags": ["environment", "prediction", "smart city"],
        "position": {"x": -15, "y": -10, "z": 8},
        "node_type": "green",
    },
    {
        "title": "Neural interface rehabilitation exosuit",
        "description": "Brain-signal driven exosuit to restore mobility for stroke recovery.",
        "category": "interdisciplinary",
        "user_id": "demo_user_005",
        "username": "NeuroMed",
        "status": "active",
        "ai_score": 91.0,
        "ai_scores": {
            "innovation": 93,
            "feasibility": 80,
            "impact": 95,
            "relevance": 90,
            "foresight": 88,
        },
        "tags": ["BCI", "rehab", "neuroscience"],
        "position": {"x": 8, "y": 15, "z": -12},
        "node_type": "purple",
    },
    {
        "title": "Blockchain carbon trading ledger",
        "description": "Decentralized carbon trading platform with transparent audit trails.",
        "category": "interdisciplinary",
        "user_id": "demo_user_006",
        "username": "CarbonLoop",
        "status": "active",
        "ai_score": 76.0,
        "ai_scores": {
            "innovation": 70,
            "feasibility": 85,
            "impact": 82,
            "relevance": 78,
            "foresight": 75,
        },
        "tags": ["blockchain", "climate", "policy"],
        "position": {"x": -8, "y": 8, "z": 18},
        "node_type": "purple",
    },
    {
        "title": "AI-assisted education equity engine",
        "description": "Personalized learning planner to narrow urban-rural education gaps.",
        "category": "social",
        "user_id": "demo_user_007",
        "username": "EquityLab",
        "status": "active",
        "ai_score": 83.0,
        "ai_scores": {
            "innovation": 78,
            "feasibility": 92,
            "impact": 88,
            "relevance": 85,
            "foresight": 80,
        },
        "tags": ["edtech", "equity", "AI"],
        "position": {"x": 10, "y": -12, "z": -15},
        "node_type": "orange",
    },
    {
        "title": "Autonomous driving ethics protocol",
        "description": "Multi-cultural ethical framework for autonomous vehicle edge cases.",
        "category": "social",
        "user_id": "demo_user_008",
        "username": "EthicsNet",
        "status": "active",
        "ai_score": 72.0,
        "ai_scores": {
            "innovation": 85,
            "feasibility": 60,
            "impact": 75,
            "relevance": 70,
            "foresight": 88,
        },
        "tags": ["ethics", "autonomy", "safety"],
        "position": {"x": -12, "y": -5, "z": -18},
        "node_type": "orange",
    },
]


async def seed_inmemory_store(store: Any) -> None:
    if not store:
        return
    try:
        existing = await store.count_ideas()
    except Exception:
        return
    if existing:
        return

    user_counts: Dict[str, int] = {}
    for idea in SAMPLE_IDEAS:
        await store.upsert_user(idea["user_id"], None, idea["username"])
        user_counts[idea["user_id"]] = user_counts.get(idea["user_id"], 0) + 1

    idea_ids = []
    now = datetime.utcnow().isoformat()
    for idea in SAMPLE_IDEAS:
        payload = {
            "id": uuid4().hex,
            "user_id": idea["user_id"],
            "title": idea["title"],
            "description": idea["description"],
            "category": idea["category"],
            "tags": idea["tags"],
            "ai_verdict": "approved",
            "ai_scores": idea["ai_scores"],
            "ai_total_score": idea["ai_score"],
            "ai_reasoning": "Seeded sample data.",
            "ai_suggestions": "",
            "node_type": idea["node_type"],
            "parent_node_id": None,
            "position_x": idea["position"]["x"],
            "position_y": idea["position"]["y"],
            "position_z": idea["position"]["z"],
            "view_count": 0,
            "like_count": 0,
            "comment_count": 0,
            "status": idea["status"],
            "created_at": now,
            "updated_at": now,
        }
        created = await store.create_idea(payload)
        idea_ids.append(created["id"])

    for user_id, count in user_counts.items():
        await store.increment_user_counts(user_id, count, count, count * 5.0)

    for idx in range(len(idea_ids)):
        for jdx in range(idx + 1, min(idx + 3, len(idea_ids))):
            await store.add_connection(
                {
                    "id": uuid4().hex,
                    "from_idea_id": idea_ids[idx],
                    "to_idea_id": idea_ids[jdx],
                    "relationship_type": "complements",
                    "strength": 0.45,
                }
            )
