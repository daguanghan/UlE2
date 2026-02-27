"""
UltraEvolve 超体网 - 结果聚合节点（阶段1）
"""
from __future__ import annotations

from typing import Any, List

from app.agents.state import AgentState


async def aggregate_results(state: AgentState, app_state: Any) -> AgentState:
    """Use LLM to aggregate multi-tool outputs, fallback to raw concatenation on failure."""
    tool_calls = state.get("tool_calls", [])
    if not tool_calls:
        return state

    merged: List[str] = []
    for call in tool_calls:
        if call.get("status") == "completed":
            merged.append(f"【{call.get('tool_name')}】\n{call.get('output', '')}")

    if not merged:
        state["result"] = "All tool executions failed. Please try again later."
        return state

    llm_client = getattr(app_state, "llm", None) if app_state else None
    completion = llm_client.get("completion") if llm_client else None
    if not completion:
        state["result"] = "\n\n---\n\n".join(merged)
        return state

    merged_text = "\n\n".join(merged)
    prompt = (
        "You are UltraEvolve result integration expert.\n\n"
        f"User original query: {state.get('query', '')}\n\n"
        "Below are raw results from multiple tools:\n"
        f"{merged_text}\n\n"
        "Please integrate the above results into a coherent, structured response:\n"
        "1. Start with one sentence summarizing findings\n"
        "2. List core findings by tool (keep titles, numbers, dates)\n"
        "3. Use clear lists or tables for multiple sources\n"
        "4. Be concise and professional, avoid repetition\n"
        "Integrated response:"
    )

    try:
        response = await completion(
            messages=[
                {"role": "system", "content": "You are a rigorous research assistant."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        content = response["choices"][0]["message"]["content"]
        if content:
            state["result"] = content
            return state
    except Exception:
        # Fallback handling
        pass

    state["result"] = "\n\n---\n\n".join(merged)
    return state
