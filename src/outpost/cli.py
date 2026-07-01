"""outpost CLI — dispatch a task to a Claude Code agent and stream it live.

    outpost list
    outpost run job-hunt --input criteria.md
    outpost run trip-planner --input trip.md --model sonnet
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from outpost.capability import Capability
from outpost.runtime import run
from outpost.session import store

CAP_DIR = Path(__file__).resolve().parents[2] / "capabilities"
WORKROOT = Path(__file__).resolve().parents[2] / "runs"


def _capabilities() -> dict[str, Path]:
    return {p.name: p for p in CAP_DIR.iterdir() if (p / "capability.yaml").exists()}


async def _print_events(session_id: str) -> None:
    q = store.subscribe(session_id)
    while True:
        ev = await q.get()
        line = ev.payload.get("text") or ev.payload.get("detail") or ""
        print(f"  ·  {ev.kind:14} {line}".rstrip())
        if ev.kind == "spawn.exit":
            return


async def _run(cap_name: str, input_path: str, model: str | None) -> int:
    caps = _capabilities()
    if cap_name not in caps:
        print(f"unknown capability {cap_name!r}. available: {', '.join(caps) or '(none)'}")
        return 2
    cap = Capability.load(caps[cap_name])
    if model:
        cap.model = model
    session_id = f"{cap_name}-{Path(input_path).stem}"
    input_text = Path(input_path).read_text()

    printer = asyncio.create_task(_run_with_printer(cap, session_id, input_text))
    ok, reason = await printer
    print(f"\n{'✅' if ok else '❌'} {cap_name}: {reason}")
    print(f"   artifact: {WORKROOT / session_id / cap.artifact}")
    return 0 if ok else 1


async def _run_with_printer(cap: Capability, session_id: str, input_text: str) -> tuple[bool, str]:
    # start runtime, then attach printer once the session exists
    task = asyncio.create_task(
        run(capability=cap, session_id=session_id, input_text=input_text, workroot=WORKROOT)
    )
    while store.get(session_id) is None:
        await asyncio.sleep(0.01)
    printer = asyncio.create_task(_print_events(session_id))
    result = await task
    printer.cancel()
    return result


def main() -> None:
    ap = argparse.ArgumentParser(prog="outpost", description="Point Claude Code at a task.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list available capabilities")
    r = sub.add_parser("run", help="run a capability")
    r.add_argument("capability")
    r.add_argument("--input", required=True, help="path to the task input (markdown/text)")
    r.add_argument("--model", default=None, help="override the capability's model")
    s = sub.add_parser("serve", help="run the HTTP trigger service")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()

    if args.cmd == "list":
        for name, folder in _capabilities().items():
            print(f"{name:16} {Capability.load(folder).description}")
        return
    if args.cmd == "serve":
        import uvicorn
        uvicorn.run("outpost.server:app", host=args.host, port=args.port)
        return
    raise SystemExit(asyncio.run(_run(args.capability, args.input, args.model)))


if __name__ == "__main__":
    main()
