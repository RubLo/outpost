"""outpost serve — trigger capabilities on demand over HTTP, watch them live.

Turns outpost from a CLI you run into a service other systems call: a webhook,
a cron job, a Slack command, or another agent can POST a goal and stream the
run. This is the "on-demand awakening" — a session wakes, does the job with its
tools, emits a watchable event stream, and produces an artifact.

    uvicorn outpost.server:app     # or:  outpost serve

    POST /run/{capability}   {"input": "...", "model": "..."}  -> {session_id}
    GET  /events/{session}   Server-Sent Events stream of the run
    GET  /sessions/{session} status + artifact path
    GET  /capabilities       what this outpost can do
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from outpost.capability import Capability
from outpost.runtime import run
from outpost.session import store

CAP_DIR = Path(__file__).resolve().parents[2] / "capabilities"
WORKROOT = Path(__file__).resolve().parents[2] / "runs"

app = FastAPI(title="outpost", description="Point Claude Code at a task; it does the rest.")


def _capabilities() -> dict[str, Path]:
    return {p.name: p for p in CAP_DIR.iterdir() if (p / "capability.yaml").exists()}


class RunRequest(BaseModel):
    input: str
    model: str | None = None
    session_id: str | None = None


@app.get("/capabilities")
def capabilities() -> list[dict]:
    return [{"name": n, "description": Capability.load(p).description} for n, p in _capabilities().items()]


@app.post("/run/{capability}")
async def trigger(capability: str, req: RunRequest) -> dict:
    caps = _capabilities()
    if capability not in caps:
        raise HTTPException(404, f"unknown capability {capability!r}")
    cap = Capability.load(caps[capability])
    if req.model:
        cap.model = req.model
    n = len(store._sessions)  # simple unique-ish id without Date/random
    session_id = req.session_id or f"{capability}-{n}"
    store.create(session_id, capability)  # created up-front so /events can subscribe immediately
    asyncio.create_task(_run(cap, session_id, req.input))
    return {"session_id": session_id, "events": f"/events/{session_id}"}


async def _run(cap: Capability, session_id: str, input_text: str) -> None:
    # session already created by the trigger; runtime.run re-creating is harmless here because
    # we pass the same id — guard against the double-create by reusing the existing session.
    try:
        await run(capability=cap, session_id=session_id, input_text=input_text, workroot=WORKROOT, _session_exists=True)
    except Exception as e:  # a crashed run should still close the stream cleanly
        from outpost.session import Event
        await store.emit(session_id, Event("spawn.exit", {"returncode": -1, "error": str(e)}))
        store.require(session_id).status = "failed"


@app.get("/events/{session_id}")
async def events(session_id: str) -> EventSourceResponse:
    async def gen():
        # replay what already happened, then stream the rest
        s = store.get(session_id)
        if s is None:
            yield {"event": "error", "data": "unknown session"}
            return
        for ev in list(s.events):
            yield {"event": ev.kind, "data": json.dumps(ev.payload)}
            if ev.kind == "spawn.exit":
                return
        q = store.subscribe(session_id)
        while True:
            ev = await q.get()
            yield {"event": ev.kind, "data": json.dumps(ev.payload)}
            if ev.kind == "spawn.exit":
                return
    return EventSourceResponse(gen())


@app.get("/sessions/{session_id}")
def session_status(session_id: str) -> dict:
    s = store.get(session_id)
    if s is None:
        raise HTTPException(404, "unknown session")
    cap = Capability.load(_capabilities()[s.capability]) if s.capability in _capabilities() else None
    artifact = str(WORKROOT / session_id / cap.artifact) if cap else None
    return {"session_id": s.id, "capability": s.capability, "status": s.status,
            "events": len(s.events), "artifact": artifact}
