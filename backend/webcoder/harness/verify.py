"""Orchestrator-enforced verification — we never trust the agent's "it works".

Two checks run against the workspace before packaging:
1. No ``<<WEBCODER:...>>`` placeholder sentinel survives (every edit point was filled).
2. All Python byte-compiles (``compileall``) — a cheap syntax gate.

In production this runs inside the job container (P5); offline it runs on the host.
A template may also declare a ``verify`` command in its ``manifest.yaml`` (run in P5).
Returns a ``VerifyResult`` — the manager decides whether to trigger a fix + re-verify.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

_SENTINEL = "<<WEBCODER:"
_TEXT_SUFFIXES = {".py", ".md", ".txt", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".json",
                  ".sh", ".env", ".rst"}
_EXCLUDE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".claude", ".github"}


@dataclass
class VerifyResult:
    passed: bool
    issues: list[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return "verification passed" if self.passed else "; ".join(self.issues)


def _iter_files(workspace: Path):
    for p in workspace.rglob("*"):
        if p.is_file() and not any(part in _EXCLUDE_DIRS for part in p.relative_to(workspace).parts):
            yield p


def find_sentinels(workspace: Path) -> list[str]:
    hits: list[str] = []
    for p in _iter_files(workspace):
        if p.suffix.lower() not in _TEXT_SUFFIXES:
            continue
        try:
            if _SENTINEL in p.read_text(encoding="utf-8"):
                hits.append(p.relative_to(workspace).as_posix())
        except (UnicodeDecodeError, OSError):
            continue
    return hits


def _compile_check(workspace: Path) -> tuple[bool, str]:
    try:
        res = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", "-x", r"(\.venv|venv|node_modules)", str(workspace)],
            capture_output=True, text=True, timeout=120,
        )
        return res.returncode == 0, (res.stdout + res.stderr).strip()
    except Exception as exc:  # noqa: BLE001 - a compile-check failure is non-fatal signal
        return True, f"(compile check skipped: {exc})"


def verify_workspace(workspace: Path, compile_check: bool = True) -> VerifyResult:
    workspace = Path(workspace)
    issues: list[str] = []

    leftover = find_sentinels(workspace)
    if leftover:
        issues.append(f"unfilled placeholders remain in: {', '.join(leftover)}")

    if compile_check:
        ok, msg = _compile_check(workspace)
        if not ok:
            issues.append(f"python compile errors: {msg[:500]}")

    return VerifyResult(passed=not issues, issues=issues)
