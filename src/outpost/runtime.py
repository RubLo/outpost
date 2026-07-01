"""Orchestrate one capability run: prepare workdir → spawn agent → quality-gate.

This is the paperclip-style control loop, generalized: dispatch a task to a
headless Claude Code agent, watch its event stream, and check the artifact it
produced against the capability's quality bar. If a cheap first pass misses the
bar, escalate to a stronger model once.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from outpost.capability import Capability
from outpost.session import Event, store
from outpost.spawner import spawn

ESCALATION_MODEL = "sonnet"


async def run(
    *,
    capability: Capability,
    session_id: str,
    input_text: str,
    workroot: Path,
    escalate: bool = True,
    _session_exists: bool = False,
) -> tuple[bool, str]:
    """Run the capability. Returns (met_quality_bar, reason)."""
    workdir = workroot / session_id
    workdir.mkdir(parents=True, exist_ok=True)
    shutil.copy(capability.skill_path, workdir / "SKILL.md")
    (workdir / "INPUT.md").write_text(input_text)

    if not _session_exists:
        store.create(session_id, capability.name)
    launch = (
        f"Begin. Read SKILL.md for your task and output contract, and INPUT.md for this "
        f"request. Produce {capability.artifact} in this directory when done."
    )

    await spawn(
        session_id=session_id, workdir=workdir, launch=launch,
        model=capability.model, allowed_tools=capability.allowed_tools,
        max_budget_usd=capability.max_budget_usd, mcp_config=capability.mcp_config,
    )
    ok, reason = capability.quality_bar.check(workdir, capability.artifact)
    if ok or not escalate or capability.model == ESCALATION_MODEL:
        store.require(session_id).status = "completed" if ok else "failed"
        return ok, reason

    # Escalate once.
    await store.emit(session_id, Event("escalate", {"from": capability.model, "to": ESCALATION_MODEL, "why": reason}))
    await spawn(
        session_id=session_id, workdir=workdir, launch=launch,
        model=ESCALATION_MODEL, allowed_tools=capability.allowed_tools,
        max_budget_usd=capability.max_budget_usd, mcp_config=capability.mcp_config,
    )
    ok, reason = capability.quality_bar.check(workdir, capability.artifact)
    store.require(session_id).status = "completed" if ok else "failed"
    return ok, reason
