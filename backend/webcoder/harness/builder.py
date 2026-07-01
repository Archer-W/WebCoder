"""HarnessBuilder — assemble the harness into a job workspace for the active agent.

Writes the instruction file (``AGENTS.md``) and stages superpowers + domain skills,
returning the staged skills dir for the adapter to point the CLI at. Called from the
manager's prepare phase, once per job.
"""

from __future__ import annotations

from pathlib import Path

from .effort import EffortPlan
from .instructions import build_instructions
from .skills_loader import stage_skills


def stage_harness(workspace: Path, *, prompt_summary: str, plan: EffortPlan,
                  interactive: bool, agent_key: str, harness_dir: Path) -> Path | None:
    """Write instructions + stage skills. Returns the staged skills dir (or None)."""
    workspace = Path(workspace)

    instructions = build_instructions(
        prompt_summary, plan, interactive=interactive, agent_key=agent_key
    )
    (workspace / "AGENTS.md").write_text(instructions, encoding="utf-8")

    skills_dir = stage_skills(workspace, harness_dir, agent_key)
    return skills_dir
