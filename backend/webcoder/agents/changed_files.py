"""Git-based changed-file detection — the authoritative source of "what did the
agent change", independent of any CLI's self-reported tool events.

A job workspace is a git repo with one ``baseline`` commit made just after the
template is copied in. After a pass, ``changed_files`` stages everything and diffs
against that baseline, so adds/edits/deletes are all captured. If git is unavailable
or the workspace was never initialised, it falls back to a filesystem walk so the
pipeline still functions (never raises).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

_IDENTITY = [
    "-c", "user.email=webcoder@local",
    "-c", "user.name=WebCoder",
    "-c", "commit.gpgsign=false",
]
_EXCLUDE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache",
                 ".mypy_cache", ".ruff_cache"}


def _git(ws: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(ws), *args],
        capture_output=True,
        text=True,
        check=check,
    )


def git_available() -> bool:
    try:
        subprocess.run(["git", "--version"], capture_output=True, check=True)
        return True
    except Exception:  # noqa: BLE001
        return False


def init_baseline(ws: Path) -> bool:
    """Init a git repo in ``ws`` and commit the current tree as ``baseline``.

    Returns True on success, False if git is unavailable (the caller then relies on the
    filesystem-walk fallback in ``changed_files``).
    """
    try:
        _git(ws, "init", "-q")
        _git(ws, *_IDENTITY, "add", "-A")
        _git(ws, *_IDENTITY, "commit", "-q", "--allow-empty", "-m", "baseline")
        return True
    except Exception:  # noqa: BLE001
        return False


def _walk(ws: Path) -> list[str]:
    out: list[str] = []
    for p in ws.rglob("*"):
        if p.is_file() and not any(part in _EXCLUDE_DIRS for part in p.relative_to(ws).parts):
            out.append(p.relative_to(ws).as_posix())
    return sorted(out)


def changed_files(ws: Path) -> list[str]:
    """Return repo-relative paths changed since ``baseline`` (sorted).

    Falls back to a full filesystem walk if this isn't a git repo.
    """
    ws = Path(ws)
    if not (ws / ".git").exists():
        return _walk(ws)
    try:
        _git(ws, *_IDENTITY, "add", "-A")
        res = _git(ws, "diff", "--cached", "--name-only", "HEAD")
        return sorted(line for line in res.stdout.splitlines() if line.strip())
    except Exception:  # noqa: BLE001
        return _walk(ws)
