"""Zip a finished job workspace into a downloadable artifact.

Excludes VCS/build/cache cruft (and the harness scaffolding we injected) so the user
gets a clean repo, not our plumbing. Deterministic ordering; returns the ZIP path.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

# Directory names pruned entirely, plus WebCoder's own injected scaffolding.
EXCLUDE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".claude", ".github",
}
EXCLUDE_FILES = {".DS_Store"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo"}
# WebCoder-internal files we stage into the workspace but never ship.
EXCLUDE_NAMES = {"REQUIREMENTS.md", "AGENTS.md"}


def _included(rel: Path) -> bool:
    if any(part in EXCLUDE_DIRS for part in rel.parts):
        return False
    if rel.name in EXCLUDE_FILES or rel.name in EXCLUDE_NAMES:
        return False
    if rel.suffix in EXCLUDE_SUFFIXES:
        return False
    return True


def zip_workspace(workspace: Path, out_path: Path,
                  arcname_root: str | None = None) -> Path:
    """Zip everything under ``workspace`` (minus excludes) into ``out_path``.

    ``arcname_root`` optionally nests the tree under a top-level folder in the ZIP
    (nicer when the user unzips). Returns ``out_path``.
    """
    workspace = Path(workspace)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    root = arcname_root or workspace.name

    files = sorted(
        p for p in workspace.rglob("*")
        if p.is_file() and _included(p.relative_to(workspace))
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            arcname = Path(root) / p.relative_to(workspace)
            zf.write(p, arcname.as_posix())
    return out_path
