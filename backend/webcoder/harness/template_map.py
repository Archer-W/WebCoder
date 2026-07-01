"""Template-map support (stub with a clean insertion point).

A "template-map" is a domain skill (NetSkills ``SKILL.md`` format) whose body is a
table of every ``<<WEBCODER:...>>`` edit point in a template: {id, file:anchor, type,
example, validation command} + replacement rules. It teaches the agent exactly where
and how to modify the uploaded template.

Authoring those maps against a real uploaded template is deferred (per the locked
decision — the user uploads the Python template later). What we ship now:
- ``scan_placeholders``: enumerate the edit points actually present in a template, the
  raw material for a template-map.
- ``draft_template_map``: turn that scan into a first-draft SKILL.md for a human (or a
  semi-automated authoring pass) to refine.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_SENTINEL_RE = re.compile(r"<<WEBCODER:([^>]*)>>")
_TEXT_SUFFIXES = {".py", ".md", ".txt", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".json",
                  ".sh", ".env", ".rst"}
_EXCLUDE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


@dataclass(frozen=True)
class Placeholder:
    id: str
    file: str
    line: int
    raw: str


def scan_placeholders(template_dir: Path) -> list[Placeholder]:
    """Enumerate every ``<<WEBCODER:...>>`` edit point in a template dir."""
    template_dir = Path(template_dir)
    out: list[Placeholder] = []
    for p in template_dir.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in _TEXT_SUFFIXES:
            continue
        if any(part in _EXCLUDE_DIRS for part in p.relative_to(template_dir).parts):
            continue
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, text in enumerate(lines, 1):
            for m in _SENTINEL_RE.finditer(text):
                out.append(Placeholder(
                    id=m.group(1).strip() or "unnamed",
                    file=p.relative_to(template_dir).as_posix(),
                    line=lineno,
                    raw=text.strip(),
                ))
    return out


def draft_template_map(template_id: str, placeholders: list[Placeholder]) -> str:
    """A first-draft template-map SKILL.md (NetSkills format) for human refinement."""
    rows = ["| id | location | example |", "|---|---|---|"]
    for ph in placeholders:
        rows.append(f"| `{ph.id}` | `{ph.file}:{ph.line}` | `{ph.raw}` |")
    table = "\n".join(rows) if placeholders else "_(no `<<WEBCODER:...>>` edit points found)_"
    return (
        "---\n"
        f"name: template-map.{template_id}\n"
        f"description: Use when filling placeholders in the '{template_id}' template — "
        "the exact edit points, their meaning, and how to validate each replacement.\n"
        "---\n\n"
        f"# Template map — {template_id}\n\n"
        "Fill each edit point below. Replace the sentinel; keep surrounding syntax valid.\n\n"
        f"{table}\n\n"
        "## Replacement rules\n\n"
        "_(Author per-placeholder rules + validation commands here, against the uploaded "
        "template code.)_\n"
    )
