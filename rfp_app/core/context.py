"""What every agent needs to run: an LLM client and the orchestration log."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..adapters.llm import LLMClient, OfflineClient
from .agent_log import AgentLog


@dataclass(frozen=True)
class AgentContext:
    llm: LLMClient = field(default_factory=OfflineClient)
    log: AgentLog = field(default_factory=AgentLog)
