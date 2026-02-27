"""
UltraEvolve 超体网 - Agent 执行器（预留）
"""
from __future__ import annotations

from typing import Any, Dict


class AgentRunner:
    """Agent 执行器（阶段0 预留实现）"""

    async def run(self, agent_name: str, payload: Dict[str, Any], app_state: Any) -> Dict[str, Any]:
        """
        执行指定 Agent（预留）

        Args:
            agent_name: Agent 名称
            payload: 输入参数
            app_state: FastAPI app.state
        """
        raise NotImplementedError("AgentRunner 尚未实现")
