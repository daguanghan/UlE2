"""
UltraEvolve 超体网 - 智能体 API 路由
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import base64
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.agents.orchestrator import HeadAgent
from app.agents.memory import AgentMemory
from app.agents.tools import list_tools
from app.agents.trust_manager import TrustManager
from app.config import get_settings
from app.services.auth_guard import require_auth
from app.services.mcp_tools_store import McpToolsStore, DEFAULT_MCP_TOOLS
from app.services.user_agents_store import UserAgentsStore

router = APIRouter(prefix="/v1/agents", tags=["agents"])

_head_agent: Optional[HeadAgent] = None


def get_head_agent(request: Request) -> HeadAgent:
    """获取或创建 HeadAgent 实例"""
    global _head_agent
    if _head_agent is None:
        _head_agent = HeadAgent(app_state=request.app.state)
    return _head_agent


class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class ConfirmRequest(BaseModel):
    run_id: str
    confirmed: bool
    feedback: Optional[str] = None


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1].strip()
    return ""


def _decode_jwt_payload(token: str) -> Dict[str, Any]:
    if not token or token.count(".") < 2:
        return {}
    payload_segment = token.split(".", 2)[1]
    padding = "=" * (-len(payload_segment) % 4)
    try:
        decoded = base64.urlsafe_b64decode(payload_segment + padding)
        return json.loads(decoded.decode("utf-8"))
    except Exception:
        return {}


def _get_user_id(request: Request) -> Optional[str]:
    token = _extract_bearer_token(request)
    payload = _decode_jwt_payload(token)
    return payload.get("sub") or payload.get("user_id") or payload.get("id")


def _ensure_admin(request: Request) -> None:
    settings = get_settings()
    admin_token = settings.admin_access_token
    if not admin_token:
        raise HTTPException(status_code=403, detail="Admin permission not configured")
    header_token = request.headers.get("X-Admin-Token", "").strip()
    if header_token != admin_token:
        raise HTTPException(status_code=403, detail="Insufficient admin permission")


@router.get("/tools")
async def tools(request: Request):
    """列出所有可用工具"""
    await require_auth(request)
    tools_map = list_tools()
    return {
        "success": True,
        "tools": [{"name": name, "description": desc} for name, desc in tools_map.items()],
    }


@router.post("/query")
async def query_agent(request: Request, body: QueryRequest):
    """发送查询 - 阶段0 会返回确认请求"""
    await require_auth(request)
    if not body.query:
        raise HTTPException(status_code=400, detail="Query is required")
    agent = get_head_agent(request)
    user_id = _get_user_id(request)
    result = await agent.process_query(query=body.query, session_id=body.session_id, user_id=user_id)
    return result


@router.post("/confirm")
async def confirm_execution(request: Request, body: ConfirmRequest):
    """确认或取消执行"""
    await require_auth(request)
    agent = get_head_agent(request)
    user_id = _get_user_id(request)
    result = await agent.confirm_execution(
        run_id=body.run_id, confirmed=body.confirmed, user_id=user_id
    )
    return result


@router.get("/runs/{run_id}")
async def get_run_status(request: Request, run_id: str):
    """查询运行状态"""
    await require_auth(request)
    agent = get_head_agent(request)
    pending = agent._pending_runs.get(run_id)
    if pending:
        return {
            "status": pending.get("status"),
            "requires_confirmation": pending.get("requires_confirmation"),
            "confirmation_message": pending.get("confirmation_message"),
        }
    return {"status": "not_found"}


@router.get("/history")
async def get_conversation_history(
    request: Request, session_id: Optional[str] = None, limit: int = 20, offset: int = 0
):
    """获取对话历史（支持分页与会话筛选）"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        return {"success": False, "error": "Database not configured", "data": [], "pagination": {}}
    memory = AgentMemory(pg_pool, session_id=session_id or "", user_id=user_id)
    data = await memory.get_user_history(limit=limit, offset=offset)
    return {
        "success": True,
        "total": len(data),
        "data": data,
        "pagination": {
            "limit": limit,
            "offset": offset,
            "has_more": len(data) == limit,
        },
    }


@router.get("/sessions")
async def get_user_sessions(request: Request, limit: int = 50, offset: int = 0):
    """获取用户会话列表"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        return {"success": False, "sessions": []}
    memory = AgentMemory(pg_pool, session_id="", user_id=user_id)
    sessions = await memory.get_user_sessions(limit=limit, offset=offset)
    return {"success": True, "sessions": sessions}


@router.get("/metrics")
async def get_agent_metrics(request: Request, days: int = 7):
    """获取智能体性能指标"""
    await require_auth(request)
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        return {"success": False, "error": "Database not configured"}
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    async with pg_pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT selected_tools, tool_calls
            FROM agent_conversations
            WHERE created_at >= $1
            """,
            cutoff,
        )
    tool_usage: Dict[str, int] = {}
    total_duration = 0.0
    duration_count = 0
    failed_count = 0
    total_queries = len(rows)
    for row in rows:
        selected = row.get("selected_tools") or []
        if isinstance(selected, str):
            try:
                selected = json.loads(selected)
            except Exception:
                selected = []
        for tool in selected:
            tool_usage[tool] = tool_usage.get(tool, 0) + 1

        tool_calls = row.get("tool_calls") or []
        if isinstance(tool_calls, str):
            try:
                tool_calls = json.loads(tool_calls)
            except Exception:
                tool_calls = []
        for call in tool_calls:
            if call.get("status") == "failed":
                failed_count += 1
            duration = call.get("duration")
            if duration is not None:
                try:
                    total_duration += float(duration)
                    duration_count += 1
                except Exception:
                    continue

    avg_duration = total_duration / max(duration_count, 1)
    success_rate = (total_queries - failed_count) / max(total_queries, 1)
    return {
        "success": True,
        "metrics": {
            "total_queries": total_queries,
            "tool_usage": tool_usage,
            "avg_duration": avg_duration,
            "failed_count": failed_count,
            "success_rate": success_rate,
        },
        "period_days": days,
    }


@router.get("/tools/list")
async def list_mcp_tools(request: Request):
    """列出 MCP 工具列表（含即将上线）"""
    pg_pool = getattr(request.app.state, "pg_pool", None)
    store = McpToolsStore(pg_pool) if pg_pool else None
    if store and pg_pool:
        tools = await store.list_tools()
        user_store = UserAgentsStore(pg_pool)
        user_tools = await user_store.list_approved_agents()
        tools.extend(user_tools)
    else:
        tools = DEFAULT_MCP_TOOLS
    return {"success": True, "tools": tools}


@router.post("/tools/register")
async def register_mcp_tool(request: Request, body: Dict[str, Any]):
    """注册新的 MCP 工具（管理员）"""
    await require_auth(request)
    _ensure_admin(request)
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        raise HTTPException(status_code=503, detail="Database not configured")
    store = McpToolsStore(pg_pool)
    tool = await store.register_tool(body)
    return {"success": True, "tool": tool}


@router.get("/trust/list")
async def list_trust(request: Request):
    """获取用户信任列表"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        return {"success": False, "trust_list": [], "threshold": TrustManager.TRUST_THRESHOLD}
    manager = TrustManager(pg_pool, user_id)
    trust_list = await manager.list_trust()
    return {
        "success": True,
        "trust_list": trust_list,
        "threshold": TrustManager.TRUST_THRESHOLD,
    }


@router.post("/trust/revoke")
async def revoke_trust(request: Request, body: Dict[str, Any]):
    """撤销工具信任"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    tool_name = body.get("tool_name")
    if not tool_name:
        raise HTTPException(status_code=400, detail="Missing tool_name")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        return {"success": False, "message": "Database not configured"}
    manager = TrustManager(pg_pool, user_id)
    await manager.revoke_trust(tool_name)
    return {"success": True, "message": f"Trust revoked for {tool_name}"}


class PublishAgentRequest(BaseModel):
    name: str
    display_name: str
    agent_type: str
    config: Dict[str, Any]
    description: Optional[str] = None
    icon: Optional[str] = None


class ApproveAgentRequest(BaseModel):
    agent_id: str
    approved: bool
    review_note: Optional[str] = None


@router.post("/user_agents/publish")
async def publish_user_agent(request: Request, body: PublishAgentRequest):
    """用户发布自定义智能体（配置版）"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        raise HTTPException(status_code=503, detail="数据库未配置")
    if body.agent_type not in ("url_api", "prompt_template"):
        raise HTTPException(status_code=400, detail="Invalid agent_type")
    store = UserAgentsStore(pg_pool)
    agent = await store.publish_agent(
        user_id=user_id,
        name=body.name,
        display_name=body.display_name,
        description=body.description or "",
        icon=body.icon or "🤖",
        agent_type=body.agent_type,
        config=body.config,
    )
    return {
        "success": True,
        "agent": agent,
        "message": "Agent submitted for review. Will be available after approval.",
    }


@router.get("/user_agents/my")
async def get_my_agents(request: Request):
    """获取当前用户发布的智能体"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        return {"success": True, "agents": []}
    store = UserAgentsStore(pg_pool)
    agents = await store.list_my_agents(user_id)
    return {"success": True, "agents": agents}


@router.post("/user_agents/approve")
async def approve_user_agent(request: Request, body: ApproveAgentRequest):
    """审核用户智能体（管理员）"""
    await require_auth(request)
    _ensure_admin(request)
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        raise HTTPException(status_code=503, detail="数据库未配置")
    store = UserAgentsStore(pg_pool)
    status = "approved" if body.approved else "rejected"
    await store.review_agent(body.agent_id, status=status, review_note=body.review_note or "")
    return {"success": True, "message": f"智能体已{status}"}


class RunAgentRequest(BaseModel):
    agent_id: Optional[str] = None
    name: Optional[str] = None
    query: str


@router.post("/user_agents/run")
async def run_user_agent(request: Request, body: RunAgentRequest):
    """执行用户配置的智能体"""
    await require_auth(request)
    user_id = _get_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="未登录")
    pg_pool = getattr(request.app.state, "pg_pool", None)
    if not pg_pool:
        raise HTTPException(status_code=503, detail="数据库未配置")
    store = UserAgentsStore(pg_pool)
    agent = await store.get_agent_for_run(body.agent_id, body.name, user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="未找到智能体")
    result = await store.run_agent(agent, body.query, request.app.state)
    return {"success": True, "result": result, "agent": agent}
