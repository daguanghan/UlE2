"""
UltraEvolve 超体网 - 人工确认节点（阶段0 核心）
"""
from __future__ import annotations

from app.agents.state import AgentState, RunStatus
from app.agents.trust_manager import TrustManager


async def request_confirmation(state: AgentState, app_state=None) -> AgentState:
    """Request human confirmation, return waiting status"""
    confirmation_status = state.get("confirmation_status")
    if confirmation_status == "confirmed":
        state["requires_confirmation"] = False
        state["status"] = RunStatus.RUNNING
        return state
    if confirmation_status == "rejected":
        state["requires_confirmation"] = False
        state["status"] = RunStatus.FAILED
        state["error"] = "User cancelled execution"
        return state

    selected_tools = state.get("selected_tools", [])
    if app_state and state.get("user_id"):
        manager = TrustManager(getattr(app_state, "pg_pool", None), state.get("user_id"))
        trusted = await manager.check_all_trusted(selected_tools)
        if trusted:
            state["requires_confirmation"] = False
            state["confirmation_status"] = "auto_approved"
            state["confirmation_message"] = "Auto-confirmed: Tool is in trust list."
            state["status"] = RunStatus.RUNNING
            state["metadata"] = {
                **(state.get("metadata") or {}),
                "auto_approved": True,
            }
            return state

    tools_desc = ", ".join(selected_tools)
    message = (
        "🤖 UltraEvolve - Execution Plan Confirmation\n\n"
        f"📋 User Query: {state.get('query', '')}\n\n"
        f"🎯 Parsed Intent: {state.get('intent', '')}\n\n"
        f"🛠️ Tools to invoke: {tools_desc}\n\n"
        "Please confirm to continue?\n"
        "- ✅ Confirm\n"
        "- ❌ Cancel"
    )

    state["requires_confirmation"] = True
    state["confirmation_status"] = "waiting"
    state["confirmation_message"] = message
    state["status"] = RunStatus.WAITING_CONFIRM
    return state
