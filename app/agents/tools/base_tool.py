"""
UltraEvolve 超体网 - Tool 基类
所有智能体工具的抽象基类，用于包装现有 pipeline
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseTool(ABC):
    """
    智能体工具抽象基类

    所有工具必须实现:
    - name: 工具名称（唯一标识）
    - description: 工具描述（用于 LLM 理解）
    - execute: 异步执行方法
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称（唯一标识）"""
        raise NotImplementedError

    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述（用于 Head-Agent 选择工具）"""
        raise NotImplementedError

    @abstractmethod
    async def execute(self, query: str, app_state: Any, **kwargs: Any) -> str:
        """
        执行工具

        Args:
            query: 用户查询
            app_state: FastAPI app.state（包含 llm, supabase 等）
            **kwargs: 其他参数

        Returns:
            str: 格式化的执行结果
        """
        raise NotImplementedError

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}: {self.name}>"
