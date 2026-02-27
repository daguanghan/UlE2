"""
UltraEvolve 超体网 - 专利工具
"""
from __future__ import annotations

from typing import Any, List

from .base_tool import BaseTool
from . import register_tool


class PatentsTool(BaseTool):
    """专利检索工具 - 包装 app/services/patents_pipeline.py"""

    @property
    def name(self) -> str:
        return "patents"

    @property
    def description(self) -> str:
        return "专利检索与验证"

    async def execute(self, query: str, app_state: Any, **kwargs: Any) -> str:
        """执行专利检索并返回摘要与列表"""
        from app.services.patents_pipeline import run_patent_search

        result = await run_patent_search(query=query, app_state=app_state)
        errors = result.get("errors") or []
        overview = result.get("result") or ""
        patents: List[dict] = result.get("patents") or []
        if errors:
            return f"❌ UltraEvolve 超体网 专利检索失败：{'；'.join(errors)}"
        lines = ["📌 UltraEvolve 超体网 专利检索结果：", ""]
        if overview:
            lines.append("### 综合概览")
            lines.append(overview)
            lines.append("")
        if patents:
            lines.append(f"### 专利列表（前 {min(5, len(patents))} 条）")
            for idx, item in enumerate(patents[:5], 1):
                title = item.get("title") or "Untitled"
                number = item.get("number") or "N/A"
                date = item.get("date") or "N/A"
                lines.append(f"{idx}. {title}")
                lines.append(f"   申请号: {number} | 日期: {date}")
        else:
            lines.append("暂无可用专利结果。")
        return "\n".join(lines)


try:
    register_tool(PatentsTool())
except ValueError:
    pass
