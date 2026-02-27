"""
UltraEvolve 超体网 - 结果格式化节点（阶段0）
"""
from __future__ import annotations

from app.agents.state import AgentState, RunStatus
from app.agents.config import BRAND_NAME_EN, BRAND_NAME_ZH


async def format_response(state: AgentState) -> AgentState:
    """Format final output"""
    if state.get("status") != RunStatus.COMPLETED:
        return state
    result = state.get("result") or ""
    header = f"📌 {BRAND_NAME_EN} Execution Result\n"
    if result and not result.startswith(header):
        state["result"] = f"{header}\n{result}"
    return state
