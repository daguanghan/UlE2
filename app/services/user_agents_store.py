from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx


class UserAgentsStore:
    def __init__(self, pool: Any) -> None:
        self.pool = pool
        self._schema_ready = False

    async def ensure_schema(self) -> None:
        if not self.pool or self._schema_ready:
            return
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_agents (
                    id TEXT PRIMARY KEY,
                    created_by TEXT NOT NULL,
                    name TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    description TEXT,
                    icon TEXT DEFAULT '🤖',
                    agent_type TEXT NOT NULL,
                    config JSONB NOT NULL,
                    status TEXT DEFAULT 'draft',
                    review_note TEXT,
                    usage_count INT DEFAULT 0,
                    rating FLOAT DEFAULT 0.0,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                )
                """
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_agents_creator ON user_agents(created_by)"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_agents_status ON user_agents(status)"
            )
        self._schema_ready = True

    async def publish_agent(
        self,
        user_id: str,
        name: str,
        display_name: str,
        description: str,
        icon: str,
        agent_type: str,
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        await self.ensure_schema()
        now = datetime.now(timezone.utc)
        record = {
            "id": f"{user_id}:{name}",
            "created_by": user_id,
            "name": name,
            "display_name": display_name,
            "description": description,
            "icon": icon,
            "agent_type": agent_type,
            "config": config,
            "status": "pending_review",
            "review_note": None,
            "usage_count": 0,
            "rating": 0.0,
            "created_at": now,
            "updated_at": now,
        }
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO user_agents (
                    id, created_by, name, display_name, description, icon,
                    agent_type, config, status, review_note, usage_count, rating, created_at, updated_at
                )
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
                ON CONFLICT (name) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    description = EXCLUDED.description,
                    icon = EXCLUDED.icon,
                    agent_type = EXCLUDED.agent_type,
                    config = EXCLUDED.config,
                    status = 'pending_review',
                    updated_at = EXCLUDED.updated_at
                """,
                record["id"],
                record["created_by"],
                record["name"],
                record["display_name"],
                record["description"],
                record["icon"],
                record["agent_type"],
                json.dumps(record["config"]),
                record["status"],
                record["review_note"],
                record["usage_count"],
                record["rating"],
                record["created_at"],
                record["updated_at"],
            )
        return record

    async def list_my_agents(self, user_id: str) -> List[Dict[str, Any]]:
        await self.ensure_schema()
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM user_agents
                WHERE created_by = $1
                ORDER BY created_at DESC
                """,
                user_id,
            )
        return [self._normalize_row(row) for row in rows]

    async def list_approved_agents(self) -> List[Dict[str, Any]]:
        await self.ensure_schema()
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT * FROM user_agents
                WHERE status = 'approved'
                ORDER BY created_at DESC
                """
            )
        tools: List[Dict[str, Any]] = []
        for row in rows:
            item = self._normalize_row(row)
            tools.append(
                {
                    "name": item.get("name"),
                    "display_name": item.get("display_name"),
                    "description": item.get("description"),
                    "status": "online",
                    "icon": item.get("icon", "🤖"),
                    "config": {"agent_id": item.get("id"), "agent_type": item.get("agent_type")},
                }
            )
        return tools

    async def review_agent(self, agent_id: str, status: str, review_note: str) -> None:
        await self.ensure_schema()
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE user_agents
                SET status = $1,
                    review_note = $2,
                    updated_at = $3
                WHERE id = $4
                """,
                status,
                review_note,
                datetime.now(timezone.utc),
                agent_id,
            )

    async def get_agent_for_run(
        self, agent_id: Optional[str], name: Optional[str], user_id: str
    ) -> Optional[Dict[str, Any]]:
        await self.ensure_schema()
        async with self.pool.acquire() as conn:
            if agent_id:
                row = await conn.fetchrow(
                    """
                    SELECT * FROM user_agents
                    WHERE id = $1 AND (status = 'approved' OR created_by = $2)
                    """,
                    agent_id,
                    user_id,
                )
            elif name:
                row = await conn.fetchrow(
                    """
                    SELECT * FROM user_agents
                    WHERE name = $1 AND (status = 'approved' OR created_by = $2)
                    """,
                    name,
                    user_id,
                )
            else:
                row = None
        if not row:
            return None
        return self._normalize_row(row)

    async def run_agent(self, agent: Dict[str, Any], query: str, app_state: Any) -> str:
        agent_type = agent.get("agent_type")
        config = agent.get("config") or {}
        if agent_type == "prompt_template":
            llm_client = getattr(app_state, "llm", None)
            completion = llm_client.get("completion") if llm_client else None
            if not completion:
                return "❌ 未配置 LLM，无法执行。"
            system_prompt = config.get("system_prompt", "你是专业助手。")
            response = await completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": query},
                ],
                temperature=float(config.get("temperature", 0.3)),
            )
            return response["choices"][0]["message"]["content"]
        if agent_type == "url_api":
            endpoint = config.get("endpoint")
            method = (config.get("method") or "POST").upper()
            if not endpoint:
                return "❌ 未配置 endpoint。"
            headers = config.get("headers") or {}
            params = config.get("params") or {}
            body_template = config.get("body_template") or {"query": "{query}"}
            payload = json.loads(
                json.dumps(body_template).replace("{query}", query)
            )
            async with httpx.AsyncClient(timeout=20.0) as client:
                if method == "GET":
                    resp = await client.get(endpoint, headers=headers, params={**params, **payload})
                else:
                    resp = await client.request(
                        method, endpoint, headers=headers, params=params, json=payload
                    )
            return resp.text[:4000]
        return "❌ 未知的智能体类型。"

    @staticmethod
    def _normalize_row(row: Any) -> Dict[str, Any]:
        item = dict(row)
        if isinstance(item.get("config"), str):
            try:
                item["config"] = json.loads(item["config"])
            except json.JSONDecodeError:
                item["config"] = {}
        return item
