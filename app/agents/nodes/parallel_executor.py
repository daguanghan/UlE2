"""
UltraEvolve 超体网 - 并行工具执行节点（阶段1）
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, List

from app.agents.state import AgentState, RunStatus, ToolCall
from app.agents.tools import get_tool


async def execute_tools_parallel(state: AgentState, app_state: Any) -> AgentState:
    """Execute selected tools in parallel and record timing."""
    selected_tools: List[str] = state.get("selected_tools", [])
    if not selected_tools:
        state["result"] = "No tools selected"
        state["status"] = RunStatus.COMPLETED
        return state

    async def run_single_tool(tool_name: str, max_retries: int = 2) -> ToolCall:
        tool_call: ToolCall = {
            "tool_name": tool_name,
            "input": {"query": state.get("query", "")},
            "output": None,
            "status": "pending",
            "error": None,
            "duration": None,
        }
        start = time.perf_counter()
        try:
            tool = get_tool(tool_name)
        except Exception as exc:
            tool_call["output"] = str(exc)
            tool_call["status"] = "failed"
            tool_call["error"] = str(exc)
            tool_call["duration"] = round(time.perf_counter() - start, 3)
            return tool_call

        for attempt in range(max_retries + 1):
            try:
                output = await tool.execute(query=state.get("query", ""), app_state=app_state)
                tool_call["output"] = output
                tool_call["status"] = "completed"
                tool_call["error"] = None
                break
            except asyncio.TimeoutError:
                error_msg = f"Execution timeout (attempt {attempt + 1})"
                tool_call["error"] = error_msg
                if attempt < max_retries:
                    await asyncio.sleep(1)
                    continue
                tool_call["status"] = "failed"
                tool_call["output"] = error_msg
            except Exception as exc:
                error_msg = str(exc)
                tool_call["error"] = error_msg
                if attempt < max_retries and "rate limit" not in error_msg.lower():
                    await asyncio.sleep(2)
                    continue
                tool_call["status"] = "failed"
                tool_call["output"] = error_msg
            if tool_call.get("status") == "failed":
                break

        tool_call["duration"] = round(time.perf_counter() - start, 3)
        return tool_call

    tool_calls = await asyncio.gather(*[run_single_tool(name) for name in selected_tools])

    state["tool_calls"] = list(tool_calls)
    state["current_step"] = state.get("current_step", 0) + len(tool_calls)
    state["status"] = RunStatus.COMPLETED

    results: List[str] = []
    success_count = 0
    failed_tools: List[str] = []

    for tc in tool_calls:
        duration = float(tc.get("duration") or 0)
        if tc.get("status") == "completed":
            success_count += 1
            results.append(
                f"### ✅ {tc['tool_name']} ({duration:.2f}s)\n\n{tc.get('output', '')}"
            )
        else:
            failed_tools.append(tc.get("tool_name", "unknown"))
            error_msg = tc.get("error") or "Unknown error"
            suggestion = ""
            lower_error = error_msg.lower()
            if "timeout" in lower_error or "timed out" in lower_error:
                suggestion = "\n💡 Suggestion: Request timeout. Network issue or query too complex. Please retry."
            elif "api" in lower_error or "key" in lower_error:
                suggestion = "\n💡 Suggestion: API configuration issue. Contact administrator."
            elif "not found" in lower_error:
                suggestion = "\n💡 Suggestion: No results found. Try different keywords."
            results.append(
                f"### ❌ {tc['tool_name']}\n\nFailed: {error_msg}{suggestion}"
            )

    total_count = len(tool_calls)
    if success_count == 0:
        summary = f"⚠️ All {total_count} tool(s) failed. Check query or retry later."
    elif success_count < total_count:
        summary = (
            f"⚠️ Partial success: {success_count}/{total_count} tool(s) succeeded. "
            f"Failed: {', '.join(failed_tools)}"
        )
    else:
        summary = f"✅ All {success_count} tool(s) succeeded"

    state["result"] = f"{summary}\n\n---\n\n" + "\n\n---\n\n".join(results)
    state["metadata"] = {
        **(state.get("metadata") or {}),
        "success_count": success_count,
        "total_count": total_count,
        "failed_tools": failed_tools,
    }
    return state
