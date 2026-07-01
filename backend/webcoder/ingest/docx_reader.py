"""Extract plain text from a .docx spec (paragraphs + tables).

Tables are flattened row-by-row (cells joined by " | ") so a rules matrix survives as
readable text for the agent. Uses python-docx over an in-memory stream.
"""

from __future__ import annotations

import io

from ..errors import IngestError


def extract_docx(data: bytes) -> str:
    try:
        import docx  # python-docx
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise IngestError("python-docx is not installed") from exc
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise IngestError(f"not a valid .docx file ({exc})") from exc

    lines: list[str] = []
    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    return "\n".join(lines).strip()
