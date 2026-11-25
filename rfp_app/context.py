"""What every agent needs to run: an LLM client and the orchestration log."""

from __future__ import annotations

from dataclasses import dataclass, field

from .agent_log import AgentLog
from .llm import LLMClient, OfflineClient


@dataclass(frozen=True)
class AgentContext:
    llm: LLMClient = field(default_factory=OfflineClient)
    log: AgentLog = field(default_factory=AgentLog)
