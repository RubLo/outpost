"""Session state + event stream for agent runs.

Minimal in-memory store: one session = an ordered list of events plus a live
async queue anyone can subscribe to (CLI printer, an SSE endpoint, an eval
reader). No database — sessions are ephemeral, the transcript on disk is the
durable record.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Event:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)


@dataclass
class Session:
    id: str
    capability: str
    status: str = "running"          # running | completed | failed
    events: list[Event] = field(default_factory=list)
    subscribers: list[asyncio.Queue] = field(default_factory=list)


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create(self, session_id: str, capability: str) -> Session:
        s = Session(id=session_id, capability=capability)
        self._sessions[session_id] = s
        return s

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def require(self, session_id: str) -> Session:
        s = self.get(session_id)
        if s is None:
            raise KeyError(f"unknown session {session_id}")
        return s

    async def emit(self, session_id: str, event: Event) -> None:
        s = self.require(session_id)
        s.events.append(event)
        for q in s.subscribers:
            await q.put(event)

    def subscribe(self, session_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self.require(session_id).subscribers.append(q)
        return q


store = SessionStore()
