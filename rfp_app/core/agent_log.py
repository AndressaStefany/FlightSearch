"""Agent orchestration log.

Every agent appends events here; the UI renders them in the "Agent orchestration"
panel and an optional sink persists them as an audit trail.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

EventKind = Literal["start", "tool", "llm", "info", "success", "warning", "human"]

ICONS: dict[str, str] = {
    "start": "▶️",
    "tool": "🛠️",
    "llm": "🧠",
    "info": "ℹ️",
    "success": "✅",
    "warning": "⚠️",
    "human": "🧑‍💼",
}


@dataclass(frozen=True)
class AgentEvent:
    agent: str
    kind: EventKind
    message: str
    detail: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))

    @property
    def icon(self) -> str:
        return ICONS[self.kind]


class AgentLog:
    """Append-only list of events, optionally mirrored to a sink (e.g. the DB)."""

    def __init__(self, sink: Callable[[AgentEvent], None] | None = None):
        self.events: list[AgentEvent] = []
        self._sink = sink

    def record(self, event: AgentEvent) -> None:
        self.events.append(event)
        if self._sink is not None:
            self._sink(event)

    def agent(self, name: str) -> AgentLogger:
        return AgentLogger(self, name)

    def clear(self) -> None:
        self.events.clear()


class AgentLogger:
    """An AgentLog bound to one agent name, so call sites stay short."""

    def __init__(self, log: AgentLog, name: str):
        self._log = log
        self._name = name

    def emit(self, kind: EventKind, message: str, detail: str = "") -> None:
        self._log.record(AgentEvent(self._name, kind, message, detail))

    def start(self, message: str, detail: str = "") -> None:
        self.emit("start", message, detail)

    def tool(self, message: str, detail: str = "") -> None:
        self.emit("tool", message, detail)

    def info(self, message: str, detail: str = "") -> None:
        self.emit("info", message, detail)

    def success(self, message: str, detail: str = "") -> None:
        self.emit("success", message, detail)

    def warning(self, message: str, detail: str = "") -> None:
        self.emit("warning", message, detail)

    def human(self, message: str, detail: str = "") -> None:
        self.emit("human", message, detail)
