"""Template catalog — lists the uploaded Python template repos in ``WC_TEMPLATES_DIR``.

A "template" is a directory the user drops in (later); each may carry an optional
``manifest.yaml`` ({name, description, tags}). With no manifest we fall back to the
directory name, so a freshly-uploaded repo shows up immediately. This is read-only
discovery; it never validates or executes template code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class TemplateSummary:
    id: str
    name: str
    description: str = ""
    tags: list[str] = field(default_factory=list)


def _load_manifest(d: Path) -> dict:
    manifest = d / "manifest.yaml"
    if not manifest.is_file():
        return {}
    try:
        data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 - a malformed manifest must not break discovery
        return {}


def list_templates(templates_dir: Path) -> list[TemplateSummary]:
    """Return one summary per immediate sub-directory of ``templates_dir`` (sorted)."""
    root = Path(templates_dir)
    if not root.is_dir():
        return []
    out: list[TemplateSummary] = []
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        m = _load_manifest(d)
        out.append(
            TemplateSummary(
                id=d.name,
                name=str(m.get("name") or d.name),
                description=str(m.get("description") or ""),
                tags=[str(t) for t in (m.get("tags") or [])],
            )
        )
    return out


def template_path(templates_dir: Path, template_id: str) -> Path | None:
    """Resolve a template id to its directory, or ``None`` if absent.

    Guards against path traversal — the id must be a single path segment.
    """
    if not template_id or "/" in template_id or "\\" in template_id or template_id.startswith("."):
        return None
    d = Path(templates_dir) / template_id
    return d if d.is_dir() else None
