"""
UltraEvolve 超体网 - Head-Agent 编排器
基于 LangGraph 的确定性图调度
"""
from __future__ import annotations

from typing import Any, Dict, Literal, Optional
from uuid import uuid4

from langgraph.graph import END, StateGraph

from app.agents.state import AgentState, RunStatus
from app.agents.memory import AgentMemory
from app.agents.nodes.intent_parser import parse_intent
from app.agents.nodes.human_confirm import request_confirmation
from app.agents.nodes.parallel_executor import execute_tools_parallel
from app.agents.nodes.aggregator import aggregate_results
from app.agents.nodes.response_formatter import format_response
from app.agents.trust_manager import TrustManager
from app.agents.tools import list_tools
from app.agents.error_handler import get_error_recovery


def should_continue(state: AgentState) -> Literal["execute", "wait", "end"]:
    """Determine whether to continue, wait for confirmation, or end"""
    if state.get("confirmation_status") == "waiting":
        return "wait"
    if state.get("confirmation_status") == "rejected":
        return "end"
    if state.get("error"):
        return "end"
    return "execute"


def create_agent_graph(app_state: Any):
    """
    创建阶段0智能体执行图

    流程: 意图解析 → 人工确认 → 并行工具执行 → 结果聚合 → 结果格式化 → 结束
    """
    graph = StateGraph(AgentState)
    graph.add_node("parse_intent", lambda s: parse_intent(s, app_state))
    graph.add_node("request_confirm", lambda s: request_confirmation(s, app_state))
    graph.add_node("execute_tools", lambda s: execute_tools_parallel(s, app_state))
    graph.add_node("aggregate", lambda s: aggregate_results(s, app_state))
    graph.add_node("format_response", format_response)

    graph.set_entry_point("parse_intent")
    graph.add_edge("parse_intent", "request_confirm")
    graph.add_conditional_edges(
        "request_confirm",
        should_continue,
        {"execute": "execute_tools", "wait": END, "end": END},
    )
    graph.add_edge("execute_tools", "aggregate")
    graph.add_edge("aggregate", "format_response")
    graph.add_edge("format_response", END)
    return graph.compile()


class HeadAgent:
    """Head Agent - UltraEvolve"""

    def __init__(self, app_state: Any):
        self.app_state = app_state
        self.graph = create_agent_graph(app_state)
        self._pending_runs: Dict[str, AgentState] = {}

    async def _save_history(self, state: AgentState) -> None:
        pg_pool = getattr(self.app_state, "pg_pool", None)
        if not pg_pool:
            return
        session_id = state.get("session_id") or uuid4().hex
        memory = AgentMemory(pg_pool, session_id=session_id, user_id=state.get("user_id"))
        await memory.save_conversation(
            user_query=state.get("query", ""),
            intent=state.get("intent") or "",
            selected_tools=state.get("selected_tools", []),
            tool_calls=state.get("tool_calls", []),
            result=state.get("result") or "",
            metadata=state.get("metadata") or {},
        )

    async def process_query(
        self,
        query: str,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Process user query"""
        run_id = session_id or uuid4().hex
        recovery = get_error_recovery()
        initial_state: AgentState = {
            "query": query,
            "user_id": user_id,
            "session_id": run_id,
            "intent": None,
            "selected_tools": [],
            "tool_calls": [],
            "current_step": 0,
            "metadata": None,
            "requires_confirmation": False,
            "confirmation_status": None,
            "confirmation_message": None,
            "result": None,
            "error": None,
            "status": RunStatus.PENDING,
        }
        fallback_state: AgentState = {
            **initial_state,
            "status": RunStatus.FAILED,
            "error": "Execution failed: system error",
        }
        result, error_msg = await recovery.execute_with_recovery(
            self.graph.ainvoke,
            initial_state,
            max_retries=2,
            fallback_result=fallback_state,
        )
        if error_msg and isinstance(result, dict):
            result["error"] = error_msg
        if result.get("status") == RunStatus.WAITING_CONFIRM:
            self._pending_runs[run_id] = result
        if result.get("status") == RunStatus.COMPLETED:
            await self._save_history(result)
        return {
            "success": result.get("status") == RunStatus.COMPLETED,
            "status": result.get("status"),
            "run_id": run_id,
            "requires_confirmation": result.get("requires_confirmation"),
            "confirmation_message": result.get("confirmation_message"),
            "result": result.get("result"),
            "error": result.get("error"),
            "available_tools": list_tools(),
            "auto_approved": bool((result.get("metadata") or {}).get("auto_approved")),
        }

    async def confirm_execution(
        self, run_id: str, confirmed: bool, user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Process user confirmation"""
        if run_id not in self._pending_runs:
            return {"success": False, "error": "No pending task found"}
        state = self._pending_runs.pop(run_id)
        state["confirmation_status"] = "confirmed" if confirmed else "rejected"
        state["requires_confirmation"] = False
        if not confirmed:
            state["status"] = RunStatus.FAILED
            state["error"] = "User cancelled execution"
            return {"success": False, "error": "用户取消执行"}

        if user_id:
            manager = TrustManager(getattr(self.app_state, "pg_pool", None), user_id)
            await manager.record_confirmation(state.get("selected_tools", []))

        recovery = get_error_recovery()
        fallback_state: AgentState = {
            **state,
            "status": RunStatus.FAILED,
            "error": "Execution failed: system error",
        }
        result, error_msg = await recovery.execute_with_recovery(
            self.graph.ainvoke,
            state,
            max_retries=2,
            fallback_result=fallback_state,
        )
        if error_msg and isinstance(result, dict):
            result["error"] = error_msg
        if result.get("status") == RunStatus.COMPLETED:
            await self._save_history(result)
        return {
            "success": result.get("status") == RunStatus.COMPLETED,
            "result": result.get("result"),
            "error": result.get("error"),
        }
