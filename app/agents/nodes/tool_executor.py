"""
UltraEvolve 超体网 - 工具执行节点（阶段0 串行调用）
"""
from __future__ import annotations

from typing import List

from app.agents.state import AgentState, RunStatus, ToolCall
from app.agents.tools import get_tool


async def execute_tools(state: AgentState, app_state) -> AgentState:
    """Execute selected tools sequentially"""
    results: List[str] = []
    tool_calls = state.get("tool_calls") or []

    for tool_name in state.get("selected_tools", []):
        tool_call: ToolCall = {
            "tool_name": tool_name,
            "input": {"query": state.get("query", "")},
            "output": None,
            "status": "pending",
            "error": None,
            "duration": None,
        }
        try:
            tool = get_tool(tool_name)
            output = await tool.execute(query=state.get("query", ""), app_state=app_state)
            tool_call["output"] = output
            tool_call["status"] = "completed"
            results.append(f"### 🔧 {tool.name}\n\n{output}")
        except Exception as exc:  # noqa: BLE001
            tool_call["output"] = str(exc)
            tool_call["status"] = "failed"
            tool_call["error"] = str(exc)
            results.append(f"### ❌ {tool_name}\n\nFailed: {exc}")
        tool_calls.append(tool_call)
        state["current_step"] = int(state.get("current_step", 0)) + 1

    state["tool_calls"] = tool_calls
    state["result"] = "\n\n---\n\n".join(results)
    state["status"] = RunStatus.COMPLETED
    return state
