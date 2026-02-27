from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


DEFAULT_MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "literature",
        "display_name": "📚 L-Search 文献搜摘",
        "description": "学术文献检索与综述",
        "status": "online",
        "icon": "📚",
        "config": {"url": "/static/literature.html"},
    },
    {
        "name": "jobs",
        "display_name": "💼 AcaJob 全球教职",
        "description": "全球学术职位搜索",
        "status": "online",
        "icon": "💼",
        "config": {"url": "/static/jobs.html"},
    },
    {
        "name": "patents",
        "display_name": "📄 Pat-Insight 专利验证",
        "description": "专利分析与技术要点提取",
        "status": "online",
        "icon": "📜",
        "config": {"url": "/static/patents.html"},
    },
    {
        "name": "roadmap",
        "display_name": "🛤️ Tech-Route 技术路线",
        "description": "学习路线规划与技术发展建议",
        "status": "online",
        "icon": "🗺️",
        "config": {"url": "/static/roadmap.html"},
    },
    {
        "name": "wechat_friend",
        "display_name": "💬 WeCh-friend 微信伴侣",
        "description": "智能微信对话辅助",
        "status": "coming_soon",
        "icon": "💬",
        "config": {},
    },
    {
        "name": "pkg",
        "display_name": "🧠 P-KG 专业知识库",
        "description": "查询 UltraEvolve 技术文档与多智能体架构资料",
        "status": "online",
        "icon": "🧠",
        "config": {
            "type": "rag",
            "source": "local_vectorstore",
            "url": "/static/agents.html#pkg",
        },
    },
    {
        "name": "ajob",
        "display_name": "🎓 AJob 学术职位申请",
        "description": "AI 驱动的学术职位申请全流程辅助",
        "status": "coming_soon",
        "icon": "🎓",
        "config": {},
    },
]


class McpToolsStore:
    def __init__(self, pool: Any) -> None:
        self.pool = pool
        self._lock = asyncio.Lock()
        self._schema_ready = False

    async def ensure_schema(self) -> None:
        if not self.pool or self._schema_ready:
            return
        async with self._lock:
            if self._schema_ready:
                return
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS mcp_tools (
                        name TEXT PRIMARY KEY,
                        display_name TEXT NOT NULL,
                        description TEXT,
                        status TEXT DEFAULT 'coming_soon',
                        mcp_endpoint TEXT,
                        icon TEXT DEFAULT '🔧',
                        config JSONB DEFAULT '{}'::jsonb,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    )
                    """
                )
                await conn.execute(
                    "CREATE INDEX IF NOT EXISTS mcp_tools_status_idx ON mcp_tools(status)"
                )
            self._schema_ready = True

    async def seed_defaults(self) -> None:
        if not self.pool:
            return
        await self.ensure_schema()
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT COUNT(*) AS cnt FROM mcp_tools")
            if row and row["cnt"]:
                return
            now = datetime.now(timezone.utc)
            records = [
                (
                    tool["name"],
                    tool["display_name"],
                    tool.get("description"),
                    tool.get("status", "coming_soon"),
                    tool.get("mcp_endpoint"),
                    tool.get("icon", "🔧"),
                    json.dumps(tool.get("config") or {}),
                    now,
                )
                for tool in DEFAULT_MCP_TOOLS
            ]
            await conn.executemany(
                """
                INSERT INTO mcp_tools (
                    name, display_name, description, status, mcp_endpoint, icon, config, created_at
                )
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                ON CONFLICT (name) DO NOTHING
                """,
                records,
            )

    async def list_tools(self) -> List[Dict[str, Any]]:
        if not self.pool:
            return []
        await self.seed_defaults()
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT name, display_name, description, status, mcp_endpoint, icon, config, created_at
                FROM mcp_tools
                ORDER BY created_at ASC
                """
            )
        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            config = item.get("config")
            if isinstance(config, str):
                try:
                    item["config"] = json.loads(config)
                except json.JSONDecodeError:
                    item["config"] = {}
            results.append(item)
        return results

    async def register_tool(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.pool:
            return payload
        await self.ensure_schema()
        record = {
            "name": payload.get("name"),
            "display_name": payload.get("display_name"),
            "description": payload.get("description"),
            "status": payload.get("status", "coming_soon"),
            "mcp_endpoint": payload.get("mcp_endpoint"),
            "icon": payload.get("icon", "🔧"),
            "config": payload.get("config") or {},
        }
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO mcp_tools (name, display_name, description, status, mcp_endpoint, icon, config)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT (name) DO UPDATE SET
                    display_name = EXCLUDED.display_name,
                    description = EXCLUDED.description,
                    status = EXCLUDED.status,
                    mcp_endpoint = EXCLUDED.mcp_endpoint,
                    icon = EXCLUDED.icon,
                    config = EXCLUDED.config
                """,
                record["name"],
                record["display_name"],
                record["description"],
                record["status"],
                record["mcp_endpoint"],
                record["icon"],
                json.dumps(record["config"]),
            )
        return record
