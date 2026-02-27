"""
UltraEvolve 超体网 - Tool 注册表
统一管理所有智能体工具
"""
from __future__ import annotations

from typing import Dict

from .base_tool import BaseTool

# 工具注册表（全局单例）
TOOL_REGISTRY: Dict[str, BaseTool] = {}


def register_tool(tool: BaseTool) -> None:
    """
    注册工具到全局注册表

    Args:
        tool: BaseTool 实例
    """
    if tool.name in TOOL_REGISTRY:
        raise ValueError(f"工具 '{tool.name}' 已存在，请使用唯一名称")
    TOOL_REGISTRY[tool.name] = tool
    print(f"✅ UltraEvolve: 已注册工具 '{tool.name}'")


def get_tool(name: str) -> BaseTool:
    """
    根据名称获取工具

    Args:
        name: 工具名称

    Returns:
        BaseTool 实例

    Raises:
        KeyError: 工具不存在
    """
    if name not in TOOL_REGISTRY:
        raise KeyError(f"工具 '{name}' 未注册")
    return TOOL_REGISTRY[name]


def list_tools() -> Dict[str, str]:
    """
    列出所有已注册工具

    Returns:
        Dict[工具名称, 工具描述]
    """
    return {name: tool.description for name, tool in TOOL_REGISTRY.items()}


__all__ = [
    "BaseTool",
    "TOOL_REGISTRY",
    "register_tool",
    "get_tool",
    "list_tools",
]


def load_default_tools() -> None:
    """加载默认工具并触发注册。"""
    # 延迟导入，避免在模块加载时引入不必要依赖
    from . import jobs_tool, literature_tool, patents_tool, roadmap_tool  # noqa: F401
    try:
        from . import pkg_tool  # noqa: F401
        print("✅ UltraEvolve: P-KG 知识库工具已加载")
    except Exception as exc:
        print(f"⚠️ UltraEvolve: P-KG 知识库未加载（可选）: {exc}")


load_default_tools()
