"""
UltraEvolve 超体网 - Agent 注册表（预留）
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class AgentSpec:
    """Agent metadata (reserved structure)"""

    name: str
    description: str
    version: str = "0.1.0"


class AgentRegistry:
    """Agent registry (Phase 0 reserved)"""

    def __init__(self) -> None:
        self._agents: Dict[str, AgentSpec] = {}

    def register(self, spec: AgentSpec) -> None:
        if spec.name in self._agents:
            raise ValueError(f"Agent '{spec.name}' already exists")
        self._agents[spec.name] = spec

    def get(self, name: str) -> Optional[AgentSpec]:
        return self._agents.get(name)

    def list(self) -> List[AgentSpec]:
        return list(self._agents.values())
