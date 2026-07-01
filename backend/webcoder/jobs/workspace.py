"""Per-job workspace preparation.

A job workspace is an isolated copy of the selected template repo (or an empty dir if
no template) under ``WC_JOBS_DIR/<job_id>/workspace``. We write the composed
``REQUIREMENTS.md`` into it and make a git ``baseline`` commit so the changed-file
differ and the packaging excludes work. Harness/skill staging is layered on in P3.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..agents.changed_files import init_baseline
from ..catalog import template_path
from ..errors import TemplateNotFoundError

_IGNORE = shutil.ignore_patterns(
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "*.pyc",
)


def _copy_template(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, dirs_exist_ok=True, ignore=_IGNORE)


def prepare_workspace(job_id: str, template_id: str | None, requirements: str,
                      templates_dir: Path, jobs_dir: Path) -> Path:
    """Create the workspace, copy the template, write REQUIREMENTS.md, git-baseline it.

    Returns the workspace path. Raises ``TemplateNotFoundError`` for an unknown template.
    """
    ws = Path(jobs_dir) / job_id / "workspace"
    ws.mkdir(parents=True, exist_ok=True)

    if template_id:
        src = template_path(templates_dir, template_id)
        if src is None:
            raise TemplateNotFoundError(f"template '{template_id}' not found")
        _copy_template(src, ws)

    (ws / "REQUIREMENTS.md").write_text(requirements, encoding="utf-8")
    init_baseline(ws)
    return ws


def append_clarifications(workspace: Path, answers: dict[str, str],
                          questions: list) -> None:
    """Append the user's clarification answers to REQUIREMENTS.md so the build pass
    sees them. ``questions`` are the ClarifyQuestion objects that were asked."""
    req = Path(workspace) / "REQUIREMENTS.md"
    by_id = {q.id: q.question for q in questions}
    lines = ["", "# Clarification answers", ""]
    for qid, answer in answers.items():
        lines.append(f"**{by_id.get(qid, qid)}**\n\n{answer}\n")
    with req.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
