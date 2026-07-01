"""Spawn a headless `claude` (Claude Code) subprocess as a task runtime.

Domain-agnostic core, generalized from a trip-generation POC. The spawner is
fire-and-forget: it launches `claude --print --output-format stream-json`,
reads stdout line-by-line into an event stream, and exits when the process does.

The agent learns its job from a teaching skill (mounted as the system prompt)
and acts through whatever tools the capability allows. Nothing here is
domain-specific — swap the skill + tools + quality bar and it runs any task.

Preamble is trimmed on purpose (no user settings, no MCP servers) so the agent
starts with a clean, cheap context.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any, Callable, Sequence

from outpost.session import Event, store


def claude_cmd(
    *,
    workdir: Path,
    launch: str,
    model: str,
    allowed_tools: Sequence[str],
    max_budget_usd: float,
    effort: str | None = None,
    mcp_config: str | None = None,
) -> list[str]:
    """Build the headless Claude Code invocation for one run."""
    cmd = [
        "claude",
        "--print",
        "--model", model,
        "--output-format", "stream-json",
        "--verbose",
        "--append-system-prompt-file", str(workdir / "SKILL.md"),
        "--tools", *allowed_tools,
        "--add-dir", str(workdir),
        "--dangerously-skip-permissions",
        "--max-budget-usd", f"{max_budget_usd:.2f}",
        "--no-session-persistence",
        "--disable-slash-commands",
        "--strict-mcp-config",
        "--setting-sources", "project",
        "--exclude-dynamic-system-prompt-sections",
    ]
    if mcp_config:
        cmd.extend(["--mcp-config", mcp_config])   # connect this capability's integrations
    if effort:
        cmd.extend(["--effort", effort])
    cmd.append(launch)
    return cmd


async def spawn(
    *,
    session_id: str,
    workdir: Path,
    launch: str,
    model: str,
    allowed_tools: Sequence[str],
    max_budget_usd: float,
    effort: str | None = None,
    mcp_config: str | None = None,
    env: dict[str, str] | None = None,
) -> int:
    """Run one agent pass. Streams events to the session store; returns exit code."""
    transcript = workdir / "transcript.jsonl"
    proc_env = {**os.environ, **(env or {})}

    await store.emit(session_id, Event("spawn.start", {"model": model, "effort": effort}))

    proc = await asyncio.create_subprocess_exec(
        *claude_cmd(
            workdir=workdir, launch=launch, model=model,
            allowed_tools=allowed_tools, max_budget_usd=max_budget_usd, effort=effort,
            mcp_config=mcp_config,
        ),
        cwd=str(workdir),
        env=proc_env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    with transcript.open("w", encoding="utf-8") as fh:
        async def pump_stdout() -> None:
            assert proc.stdout is not None
            while line := await proc.stdout.readline():
                decoded = line.decode("utf-8", errors="replace")
                fh.write(decoded)
                fh.flush()
                await _forward(session_id, decoded.rstrip("\n"))

        async def pump_stderr() -> None:
            assert proc.stderr is not None
            while line := await proc.stderr.readline():
                await store.emit(session_id, Event("stderr", {"line": line.decode(errors="replace").rstrip()}))

        await asyncio.gather(pump_stdout(), pump_stderr())

    rc = await proc.wait()
    await store.emit(session_id, Event("spawn.exit", {"returncode": rc}))
    return rc


async def _forward(session_id: str, line: str) -> None:
    """Translate one stream-json record into a thin session event."""
    if not line.strip():
        return
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        await store.emit(session_id, Event("stdout", {"line": line[:300]}))
        return

    kind = record.get("type")
    if kind == "system" and record.get("subtype") == "init":
        await store.emit(session_id, Event("agent.init", {
            "model": record.get("model"), "tools_n": len(record.get("tools", [])),
        }))
    elif kind == "assistant":
        for block in record.get("message", {}).get("content", []):
            if block.get("type") == "text" and (t := (block.get("text") or "").strip()):
                await store.emit(session_id, Event("agent.text", {"text": t[:200]}))
            elif block.get("type") == "tool_use":
                name = block.get("name")
                detail = block.get("input", {}).get("command", "") if name == "Bash" else ""
                await store.emit(session_id, Event("agent.tool", {"tool": name, "detail": detail[:200]}))
    elif kind == "result":
        await store.emit(session_id, Event("agent.result", {
            "num_turns": record.get("num_turns"),
            "total_cost_usd": record.get("total_cost_usd"),
            "duration_ms": record.get("duration_ms"),
        }))
