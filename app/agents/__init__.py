"""
UltraEvolve 超体网 - 多智能体模块

阶段0: 个人闭环 - 串行执行 + 人工确认
"""
from __future__ import annotations

from .state import AgentState, RunStatus, ToolCall
from .tools import BaseTool, TOOL_REGISTRY, register_tool, get_tool, list_tools
from .config import (
    BRAND_NAME_EN,
    BRAND_NAME_ZH,
    BRAND_SLOGAN,
    REQUIRE_CONFIRMATION,
)

__version__ = "0.1.0-phase0"

__all__ = [
    # 状态
    "AgentState",
    "RunStatus",
    "ToolCall",
    # 工具
    "BaseTool",
    "TOOL_REGISTRY",
    "register_tool",
    "get_tool",
    "list_tools",
    # 配置
    "BRAND_NAME_EN",
    "BRAND_NAME_ZH",
    "BRAND_SLOGAN",
    "REQUIRE_CONFIRMATION",
]

print(f"🚀 {BRAND_NAME_EN} Agents module loaded - {__version__}")
