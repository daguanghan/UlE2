"""
UltraEvolve 超体网 - 对话历史存储
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4


class AgentMemory:
    """Conversation history management (requires Postgres connection pool)."""

    _schema_ready = False

    def __init__(self, pg_pool: Any, session_id: str, user_id: Optional[str] = None) -> None:
        self.pg_pool = pg_pool
        self.session_id = session_id
        self.user_id = user_id

    async def ensure_schema(self) -> None:
        if not self.pg_pool or AgentMemory._schema_ready:
            return
        statements = [
            """
            CREATE TABLE IF NOT EXISTS agent_conversations (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                user_id TEXT,
                user_query TEXT NOT NULL,
                intent TEXT,
                selected_tools JSONB,
                tool_calls JSONB,
                result TEXT,
                metadata JSONB,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_agent_conversations_session_time
            ON agent_conversations(session_id, created_at DESC);
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_agent_conversations_user_time
            ON agent_conversations(user_id, created_at DESC);
            """,
        ]
        async with self.pg_pool.acquire() as conn:
            for stmt in statements:
                await conn.execute(stmt)
        AgentMemory._schema_ready = True

    async def save_conversation(
        self,
        user_query: str,
        intent: str,
        selected_tools: List[str],
        tool_calls: List[Dict[str, Any]],
        result: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not self.pg_pool:
            return
        await self.ensure_schema()
        record_id = uuid4().hex
        async with self.pg_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO agent_conversations (
                    id, session_id, user_id, user_query, intent,
                    selected_tools, tool_calls, result, metadata, created_at
                )
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
                """,
                record_id,
                self.session_id,
                self.user_id,
                user_query,
                intent,
                json.dumps(selected_tools),
                json.dumps(tool_calls),
                result,
                json.dumps(metadata or {}),
                datetime.now(timezone.utc),
            )

    async def get_recent_history(self, limit: int = 5) -> List[Dict[str, Any]]:
        if not self.pg_pool or not self.session_id:
            return []
        await self.ensure_schema()
        async with self.pg_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, session_id, user_query, intent, selected_tools,
                       tool_calls, result, metadata, created_at
                FROM agent_conversations
                WHERE session_id = $1
                ORDER BY created_at DESC
                LIMIT $2
                """,
                self.session_id,
                limit,
            )
        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            for key in ("selected_tools", "tool_calls", "metadata"):
                value = item.get(key)
                if isinstance(value, str):
                    try:
                        item[key] = json.loads(value)
                    except json.JSONDecodeError:
                        item[key] = [] if key != "metadata" else {}
            results.append(item)
        return results

    async def get_user_history(self, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        if not self.pg_pool or not self.user_id:
            return []
        await self.ensure_schema()
        params: List[Any] = [self.user_id]
        clause = "WHERE user_id = $1"
        if self.session_id:
            params.append(self.session_id)
            clause += f" AND session_id = ${len(params)}"
        params.extend([limit, offset])
        async with self.pg_pool.acquire() as conn:
            rows = await conn.fetch(
                f"""
                SELECT id, session_id, user_query, intent, selected_tools,
                       tool_calls, result, metadata, created_at
                FROM agent_conversations
                {clause}
                ORDER BY created_at DESC
                LIMIT ${len(params) - 1}
                OFFSET ${len(params)}
                """,
                *params,
            )
        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            for key in ("selected_tools", "tool_calls", "metadata"):
                value = item.get(key)
                if isinstance(value, str):
                    try:
                        item[key] = json.loads(value)
                    except json.JSONDecodeError:
                        item[key] = [] if key != "metadata" else {}
            results.append(item)
        return results

    async def get_user_sessions(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        if not self.pg_pool or not self.user_id:
            return []
        await self.ensure_schema()
        async with self.pg_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT session_id,
                       MAX(created_at) AS last_activity,
                       COUNT(*) AS message_count
                FROM agent_conversations
                WHERE user_id = $1
                GROUP BY session_id
                ORDER BY last_activity DESC
                LIMIT $2
                OFFSET $3
                """,
                self.user_id,
                limit,
                offset,
            )
        return [dict(row) for row in rows]
