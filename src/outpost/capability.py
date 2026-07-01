"""A capability = everything the runtime needs to point Claude Code at a task.

It's just data + a folder:
- a teaching skill (SKILL.md) that tells the agent its job and output contract
- the tools the agent is allowed to use
- a quality bar the produced artifact must clear
- the artifact filename the agent must write

Add a capability by dropping a folder in `capabilities/` — no code changes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class QualityBar:
    artifact_exists: bool = True
    min_items: int = 0            # if the artifact is a JSON list/object with "items"

    def check(self, workdir: Path, artifact: str) -> tuple[bool, str]:
        path = workdir / artifact
        if self.artifact_exists and not path.exists():
            return False, f"artifact {artifact} not written"
        if self.min_items and path.exists():
            try:
                data = json.loads(path.read_text())
            except (json.JSONDecodeError, OSError) as e:
                return False, f"artifact not valid JSON: {e}"
            items = data.get("items", data) if isinstance(data, dict) else data
            n = len(items) if isinstance(items, list) else 0
            if n < self.min_items:
                return False, f"only {n} items, need {self.min_items}"
        return True, "ok"


@dataclass
class Capability:
    name: str
    description: str
    skill_path: Path
    allowed_tools: list[str] = field(default_factory=lambda: ["Bash"])
    model: str = "sonnet"
    max_budget_usd: float = 2.0
    artifact: str = "output.json"
    quality_bar: QualityBar = field(default_factory=QualityBar)
    mcp_config: str | None = None   # path to an MCP config → connect Slack/GitHub/etc. integrations

    @classmethod
    def load(cls, folder: Path) -> "Capability":
        spec = yaml.safe_load((folder / "capability.yaml").read_text())
        qb = spec.get("quality_bar", {})
        return cls(
            name=spec["name"],
            description=spec.get("description", ""),
            skill_path=folder / "SKILL.md",
            allowed_tools=spec.get("allowed_tools", ["Bash"]),
            model=spec.get("model", "sonnet"),
            max_budget_usd=float(spec.get("max_budget_usd", 2.0)),
            artifact=spec.get("artifact", "output.json"),
            mcp_config=(str(folder / spec["mcp_config"]) if spec.get("mcp_config") else None),
            quality_bar=QualityBar(
                artifact_exists=qb.get("artifact_exists", True),
                min_items=int(qb.get("min_items", 0)),
            ),
        )
