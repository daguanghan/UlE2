"""
UltraEvolve 超体网 - 职位工具
"""
from __future__ import annotations

from typing import Any, List

from .base_tool import BaseTool
from . import register_tool


class JobsTool(BaseTool):
    """职位搜索工具 - 包装 app/services/jobs_pipeline.py"""

    @property
    def name(self) -> str:
        return "jobs"

    @property
    def description(self) -> str:
        return "全球教职与职位搜索"

    async def execute(self, query: str, app_state: Any, **kwargs: Any) -> str:
        """执行职位搜索并返回摘要与列表"""
        from app.services.jobs_pipeline import search_jobs

        region = str(kwargs.get("region", "global"))
        posted_within_days = int(kwargs.get("posted_within_days", 30))
        mode = str(kwargs.get("mode", "search"))
        selected_sources = kwargs.get("selected_sources")
        levels = kwargs.get("levels")
        auto_translate = bool(kwargs.get("auto_translate", True))
        fuzzy = bool(kwargs.get("fuzzy", True))
        custom_sites = kwargs.get("custom_sites")

        result = await search_jobs(
            app_state=app_state,
            keywords=query,
            region=region,
            posted_within_days=posted_within_days,
            auto_refresh=True,
            mode=mode,
            selected_sources=selected_sources,
            levels=levels,
            auto_translate=auto_translate,
            fuzzy=fuzzy,
            custom_sites=custom_sites,
        )
        errors = result.get("errors") or []
        items: List[dict] = result.get("result") or []
        if errors:
            return f"❌ UltraEvolve 超体网 职位搜索失败：{'；'.join(errors)}"
        lines = ["💼 UltraEvolve 超体网 职位搜索结果：", ""]
        if items:
            lines.append(f"### 职位列表（前 {min(5, len(items))} 条）")
            for idx, job in enumerate(items[:5], 1):
                title = job.get("title") or "Untitled"
                org = job.get("org") or "N/A"
                location = job.get("location") or "N/A"
                date = job.get("date") or "N/A"
                lines.append(f"{idx}. {title}")
                lines.append(f"   机构: {org} | 地点: {location} | 截止: {date}")
        else:
            lines.append("暂无可用职位结果。")
        return "\n".join(lines)


try:
    register_tool(JobsTool())
except ValueError:
    pass
