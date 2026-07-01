# Claude Code is a task runtime — not just a pair programmer

Most people run Claude Code to write code. But strip away the framing and what you actually have
is a capable agent that can *read instructions, use tools, reason toward a goal, and produce an
artifact* — headless, on demand. That's not a coding assistant. That's a **general worker**.

`outpost` is a small runtime built on that observation. This is the thinking behind it.

## The pattern

Give a headless Claude Code agent three things and it will get a real job done:

1. **A goal** — the task, in plain language (an `INPUT.md`).
2. **A teaching skill** — a short markdown file that tells it the output contract and which
   tools to use, but *not* the procedure. The reasoning stays the agent's.
3. **Real tools** — web search, a shell, `gh`, an MCP integration. It acts on the world, it
   doesn't just describe it.

Then you don't script the task. You let the agent decide how, and you check the result.

```
goal + tools + a bar to clear  →  spawn headless Claude Code  →  artifact
```

## Why this isn't just for coding

The two capabilities outpost ships with are deliberately *not* software tasks:

- **job-hunt** — searches the real web, shortlists currently-open roles, explains the fit.
- **trip-planner** — researches a destination and builds a day-by-day itinerary with sources.

Same runtime, zero code changes between them — only the skill file and the allowed tools differ.
A third, **repo-triage**, *does* touch code, but by driving the real `gh` CLI to investigate an
issue and write a fix plan — automation, not autocomplete.

The point: knowledge work, research, ops, triage, recurring chores — anything with a clear goal
and the right tools — is in reach. Coding is one instance, not the category.

## What makes it reliable instead of a demo

A single agent call is a demo. A runtime needs guardrails:

- **A quality bar.** The produced artifact is checked (exists, has enough content, is valid). A
  run that misses the bar isn't silently accepted.
- **Cheap-first, escalate.** Try a fast model; only escalate to a stronger one if the bar misses.
  Most tasks don't need the expensive model.
- **Evidence, not vibes.** Capabilities ask the agent to write a ledger of its non-obvious
  decisions alongside the artifact, so a run is auditable after the fact.
- **A trimmed context.** The agent spawns without your personal settings or MCP servers — a
  clean, cheap start scoped to the task.

## On-demand awakening

The runtime is triggerable. A webhook, a cron job, a Slack command, or *another agent* can POST
a goal, watch the run stream live, and collect the artifact. That's the shape of something you
build on — an agent worker you wake when you need it, not a chat you babysit.

## Inspiration

The control-plane model here — dispatch tasks to agents, watch an event stream, keep humans in
the loop, govern the run — is heavily inspired by [paperclip.ai](https://paperclip.ai). outpost
is a small, self-hostable take on that idea, built specifically on Claude Code.

---

*By [Ruben Tugnolo](https://www.linkedin.com/in/ruben-tugnolo-0a9696153).*
