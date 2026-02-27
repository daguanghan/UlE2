"""
UltraEvolve 超体网 - LangGraph 状态定义
用于 Head-Agent 编排多智能体执行流程
"""
from __future__ import annotations

from enum import Enum
from typing import Any, List, Optional, TypedDict


class RunStatus(str, Enum):
    """运行状态枚举"""

    PENDING = "pending"
    RUNNING = "running"
    WAITING_CONFIRM = "waiting_confirm"  # Phase 0 key status
    COMPLETED = "completed"
    FAILED = "failed"


class ToolCall(TypedDict):
    """工具调用记录"""

    tool_name: str
    input: dict
    output: Optional[Any]
    status: str
    error: Optional[str]
    duration: Optional[float]


class AgentState(TypedDict):
    """
    LangGraph 图状态 - UltraEvolve 多智能体执行状态

    阶段0: 串行执行 + 人工确认
    """

    # === Input ===
    query: str
    user_id: Optional[str]
    session_id: Optional[str]

    # === Processing ===
    intent: Optional[str]
    selected_tools: List[str]
    tool_calls: List[ToolCall]
    current_step: int
    metadata: Optional[dict]

    # === Human confirmation (Phase 0 key) ===
    requires_confirmation: bool
    confirmation_status: Optional[str]
    confirmation_message: Optional[str]

    # === Output ===
    result: Optional[str]
    error: Optional[str]
    status: RunStatus
