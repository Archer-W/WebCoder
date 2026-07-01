"""Merge the user's prompt + an optional uploaded spec (Word/PDF/text) into a single
``REQUIREMENTS.md`` string handed to the agent.

Dispatch is by file extension; an unsupported type raises ``IngestError`` (mapped to
HTTP 422). The prompt and the document are kept as clearly-labelled sections so the
agent can tell what came from where.
"""

from __future__ import annotations

from .docx_reader import extract_docx
from .pdf_reader import extract_pdf
from ..errors import IngestError

_SUPPORTED = {".docx", ".pdf", ".txt", ".md"}


def extract_text(filename: str, data: bytes) -> str:
    """Extract readable text from an uploaded document by extension."""
    name = (filename or "").lower()
    if name.endswith(".docx"):
        return extract_docx(data)
    if name.endswith(".pdf"):
        return extract_pdf(data)
    if name.endswith((".txt", ".md")):
        try:
            return data.decode("utf-8", errors="replace").strip()
        except Exception as exc:  # noqa: BLE001
            raise IngestError(f"could not decode text file ({exc})") from exc
    supported = ", ".join(sorted(_SUPPORTED))
    raise IngestError(f"unsupported file type '{filename}'. Supported: {supported}")


def build_requirements(prompt: str, filename: str | None = None,
                       data: bytes | None = None) -> str:
    """Compose the requirements markdown from the prompt and/or an uploaded spec."""
    sections: list[str] = []
    prompt = (prompt or "").strip()
    if prompt:
        sections.append("# Requirements (prompt)\n\n" + prompt)
    if data:
        doc_text = extract_text(filename or "upload", data)
        if doc_text:
            sections.append(f"# Requirements (from {filename})\n\n{doc_text}")
    if not sections:
        raise IngestError("no requirements provided (empty prompt and no document)")
    return "\n\n".join(sections) + "\n"
