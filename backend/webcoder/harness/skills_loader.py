"""Stage harness skills into a job workspace for the active agent.

superpowers is vendored under ``WC_HARNESS_DIR/superpowers`` and domain skills under
``WC_HARNESS_DIR/skills`` (NetSkills ``SKILL.md`` format). We copy them into the
workspace at the location the agent auto-discovers:
- Claude Code / simulated: ``.claude/skills/``
- Copilot:                 ``.github/skills/``

Copying (rather than referencing the host ``~/.claude`` cache) makes the run
reproducible and works inside the network-isolated container. Returns the staged
skills directory (or ``None`` if there was nothing to stage — e.g. a fresh install
with no vendored skills yet, as in offline tests).
"""

from __future__ import annotations

import shutil
from pathlib import Path

_SKILLS_SUBDIR = {
    "claude_code": ".claude/skills",
    "simulated": ".claude/skills",
    "copilot": ".github/skills",
}


def _copy_tree_into(src: Path, dst: Path) -> bool:
    if not src.is_dir():
        return False
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)
    return True


def stage_skills(workspace: Path, harness_dir: Path, agent_key: str) -> Path | None:
    """Copy vendored superpowers + domain skills into the workspace. Returns the
    staged skills dir, or None if nothing was available to stage."""
    workspace = Path(workspace)
    harness_dir = Path(harness_dir)
    subdir = _SKILLS_SUBDIR.get(agent_key, ".claude/skills")
    target = workspace / subdir

    staged = False
    # superpowers/<skill>/SKILL.md ...
    staged |= _copy_tree_into(harness_dir / "superpowers", target)
    # domain skills (+ MANIFEST.md)
    staged |= _copy_tree_into(harness_dir / "skills", target)

    return target if staged else None
