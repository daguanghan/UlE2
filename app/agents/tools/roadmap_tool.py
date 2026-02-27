"""
UltraEvolve 超体网 - 路线工具
"""
from __future__ import annotations

from typing import Any

from .base_tool import BaseTool
from . import register_tool


class RoadmapTool(BaseTool):
    """技术路线工具 - 包装 app/services/roadmap_pipeline.py"""

    @property
    def name(self) -> str:
        return "roadmap"

    @property
    def description(self) -> str:
        return "技术路线与规划"

    async def execute(self, query: str, app_state: Any, **kwargs: Any) -> str:
        """执行技术路线规划"""
        from app.services.roadmap_pipeline import run_roadmap_pipeline

        result = await run_roadmap_pipeline(idea=query, app_state=app_state)
        errors = result.get("errors") or []
        payload = result.get("result") or {}
        markdown = payload.get("markdown") if isinstance(payload, dict) else ""
        if errors:
            return f"❌ UltraEvolve 超体网 路线规划失败：{'；'.join(errors)}"
        if markdown:
            return f"🧭 UltraEvolve 超体网 技术路线规划：\n\n{markdown}"
        return "🧭 UltraEvolve 超体网 未能生成技术路线。"


try:
    register_tool(RoadmapTool())
except ValueError:
    pass
