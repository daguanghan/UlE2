"""
UltraEvolve 超体网 - 文献工具
"""
from __future__ import annotations

from typing import Any, List

from .base_tool import BaseTool
from . import register_tool


class LiteratureTool(BaseTool):
    """文献搜索工具 - 包装 app/services/literature_pipeline.py"""

    @property
    def name(self) -> str:
        return "literature"

    @property
    def description(self) -> str:
        return "搜索和分析学术文献、论文、研究综述"

    async def execute(self, query: str, app_state: Any, **kwargs: Any) -> str:
        """执行文献检索并返回摘要与列表"""
        from app.services.literature_pipeline import run_literature_pipeline

        mode = str(kwargs.get("mode", "search"))
        size = str(kwargs.get("size", "10"))
        selected_sources = kwargs.get("selected_sources")
        fuzzy = bool(kwargs.get("fuzzy", True))
        auto_translate = bool(kwargs.get("auto_translate", True))
        custom_sites = kwargs.get("custom_sites")

        result = await run_literature_pipeline(
            query=query,
            app_state=app_state,
            mode=mode,
            selected_sources=selected_sources,
            fuzzy=fuzzy,
            auto_translate=auto_translate,
            size=size,
            custom_sites=custom_sites,
        )
        errors = result.get("errors") or []
        summary = result.get("result") or ""
        sources: List[dict] = result.get("sources") or []
        if errors:
            return f"❌ UltraEvolve 超体网 文献检索失败：{'；'.join(errors)}"
        lines = ["📚 UltraEvolve 超体网 文献检索结果：", ""]
        if summary:
            lines.append("### 综合摘要")
            lines.append(summary)
            lines.append("")
        if sources:
            lines.append(f"### 相关文献（前 {min(5, len(sources))} 条）")
            for idx, paper in enumerate(sources[:5], 1):
                title = paper.get("title") or "Untitled"
                year = paper.get("year") or "N/A"
                source = paper.get("source") or "unknown"
                lines.append(f"{idx}. {title}")
                lines.append(f"   年份: {year} | 来源: {source}")
        else:
            lines.append("暂无可用文献结果。")
        return "\n".join(lines)


try:
    register_tool(LiteratureTool())
except ValueError:
    pass
