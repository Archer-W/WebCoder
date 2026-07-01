"""Extract plain text from a PDF spec (page by page) with pypdf — pure-python, no
system dependencies. Layout fidelity is best-effort; the goal is to hand the agent the
readable requirements text, not to reconstruct formatting.
"""

from __future__ import annotations

import io

from ..errors import IngestError


def extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise IngestError("pypdf is not installed") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise IngestError(f"not a valid PDF file ({exc})") from exc

    parts: list[str] = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 - a bad page must not sink the whole doc
            text = ""
        text = text.strip()
        if text:
            parts.append(text)
    return "\n\n".join(parts).strip()
