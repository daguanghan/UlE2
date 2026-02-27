"""
UltraEvolve 超体网 - 工具信任管理器
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class TrustManager:
    """Manage user trust rules for tools"""

    TRUST_THRESHOLD = 10

    def __init__(self, pg_pool: Any, user_id: Optional[str]) -> None:
        self.pg_pool = pg_pool
        self.user_id = user_id
        self._lock = asyncio.Lock()
        self._schema_ready = False

    async def ensure_schema(self) -> None:
        if not self.pg_pool or self._schema_ready:
            return
        async with self._lock:
            if self._schema_ready:
                return
            async with self.pg_pool.acquire() as conn:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS user_tool_trust (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL,
                        tool_name TEXT NOT NULL,
                        confirm_count INT DEFAULT 0,
                        auto_trust BOOLEAN DEFAULT FALSE,
                        last_confirmed_at TIMESTAMPTZ,
                        created_at TIMESTAMPTZ DEFAULT NOW(),
                        updated_at TIMESTAMPTZ DEFAULT NOW(),
                        UNIQUE(user_id, tool_name)
                    )
                    """
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_user_tool_trust ON user_tool_trust(user_id, tool_name)"
                )
            self._schema_ready = True

    async def check_all_trusted(self, tool_names: List[str]) -> bool:
        if not self.pg_pool or not self.user_id or not tool_names:
            return False
        await self.ensure_schema()
        async with self.pg_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT tool_name, auto_trust
                FROM user_tool_trust
                WHERE user_id = $1 AND tool_name = ANY($2)
                """,
                self.user_id,
                tool_names,
            )
        trusted_map = {row["tool_name"]: row["auto_trust"] for row in rows}
        return all(trusted_map.get(name) for name in tool_names)

    async def record_confirmation(self, tool_names: List[str]) -> None:
        if not self.pg_pool or not self.user_id or not tool_names:
            return
        await self.ensure_schema()
        now = datetime.now(timezone.utc)
        async with self.pg_pool.acquire() as conn:
            for tool_name in tool_names:
                row = await conn.fetchrow(
                    """
                    SELECT id, confirm_count
                    FROM user_tool_trust
                    WHERE user_id = $1 AND tool_name = $2
                    """,
                    self.user_id,
                    tool_name,
                )
                if row:
                    confirm_count = int(row["confirm_count"]) + 1
                    auto_trust = confirm_count >= self.TRUST_THRESHOLD
                    await conn.execute(
                        """
                        UPDATE user_tool_trust
                        SET confirm_count = $1,
                            auto_trust = $2,
                            last_confirmed_at = $3,
                            updated_at = $3
                        WHERE id = $4
                        """,
                        confirm_count,
                        auto_trust,
                        now,
                        row["id"],
                    )
                else:
                    await conn.execute(
                        """
                        INSERT INTO user_tool_trust (
                            id, user_id, tool_name, confirm_count,
                            auto_trust, last_confirmed_at, created_at, updated_at
                        )
                        VALUES ($1,$2,$3,$4,$5,$6,$6,$6)
                        """,
                        f"{self.user_id}:{tool_name}",
                        self.user_id,
                        tool_name,
                        1,
                        False,
                        now,
                    )

    async def list_trust(self) -> List[Dict[str, Any]]:
        if not self.pg_pool or not self.user_id:
            return []
        await self.ensure_schema()
        async with self.pg_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT tool_name, confirm_count, auto_trust, last_confirmed_at
                FROM user_tool_trust
                WHERE user_id = $1
                ORDER BY confirm_count DESC
                """,
                self.user_id,
            )
        return [dict(row) for row in rows]

    async def revoke_trust(self, tool_name: str) -> None:
        if not self.pg_pool or not self.user_id:
            return
        await self.ensure_schema()
        async with self.pg_pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE user_tool_trust
                SET auto_trust = FALSE,
                    updated_at = $1
                WHERE user_id = $2 AND tool_name = $3
                """,
                datetime.now(timezone.utc),
                self.user_id,
                tool_name,
            )
