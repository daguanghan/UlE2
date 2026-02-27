from __future__ import annotations

import asyncio
import os
from pathlib import Path
import sys
from uuid import uuid4

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
sys.path.insert(0, str(BASE_DIR))

try:
    import asyncpg
except Exception as exc:  # pragma: no cover
    raise SystemExit(f"asyncpg is required: {exc}")

from app.services.dreamcreator_store import PostgresDreamCreatorStore


TYPE_MAP = {
    "academic": "blue",
    "engineering": "green",
    "interdisciplinary": "purple",
    "social": "orange",
}

SAMPLE_IDEAS = [
    {
        "title": "AI-driven bridge integrity detection",
        "description": "Computer vision and deep learning pipeline that detects bridge cracks with 95% precision.",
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
    },
    {
        "title": "Quantum entanglement communication lattice",
        "description": "Secure entanglement-based communication network for tamper-proof data transfer.",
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
    },
    {
        "title": "Carbon nanotube supercapacitor grid",
        "description": "Graphene nanotube composite boosts energy density 3x with minute-level recharge times.",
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
    },
    {
        "title": "City air quality forecasting mesh",
        "description": "Forecasts pollution 48 hours ahead by fusing meteorological, traffic, and industrial data.",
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
    },
    {
        "title": "Neural interface rehabilitation exosuit",
        "description": "Brain-signal driven exosuit that restores mobility for stroke recovery patients.",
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
    },
    {
        "title": "Blockchain carbon trading ledger",
        "description": "Decentralized carbon trading platform with transparent audit trails and anti-tamper proofs.",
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
    },
    {
        "title": "AI-assisted education equity engine",
        "description": "Personalized learning planner that narrows urban-rural education gaps with adaptive curricula.",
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
    },
    {
        "title": "Autonomous driving ethics protocol",
        "description": "Multi-cultural ethical decision framework for autonomous vehicles in edge-case scenarios.",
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
    },
]


async def seed(reset: bool = True) -> int:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set.")
        return 1

    pool = await asyncpg.create_pool(database_url, min_size=1, max_size=4)
    store = PostgresDreamCreatorStore(pool)
    await store.ensure_schema()

    if reset:
        async with pool.acquire() as conn:
            await conn.execute("DELETE FROM dreamcreator_connections")
            await conn.execute("DELETE FROM dreamcreator_comments")
            await conn.execute("DELETE FROM dreamcreator_likes")
            await conn.execute("DELETE FROM dreamcreator_ideas")
        print("Cleared existing DreamCreator ideas.")

    user_counts = {}
    for idea in SAMPLE_IDEAS:
        await store.upsert_user(idea["user_id"], None, idea["username"])
        user_counts[idea["user_id"]] = user_counts.get(idea["user_id"], 0) + 1

    for idea in SAMPLE_IDEAS:
        idea_id = uuid4().hex
        node_type = TYPE_MAP.get(idea["category"], "blue")
        payload = {
            "id": idea_id,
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
            "node_type": node_type,
            "parent_node_id": None,
            "position_x": idea["position"]["x"],
            "position_y": idea["position"]["y"],
            "position_z": idea["position"]["z"],
            "view_count": 0,
            "like_count": 0,
            "comment_count": 0,
            "status": idea["status"],
        }
        await store.create_idea(payload)
        print(f"Seeded: {idea['title']}")

    for user_id, count in user_counts.items():
        await store.increment_user_counts(user_id, count, count, count * 5.0)

    await pool.close()
    print("Seed completed.")
    return 0


def main() -> None:
    reset = "--keep" not in os.sys.argv
    exit_code = asyncio.run(seed(reset=reset))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
