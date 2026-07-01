"""P2 — document ingestion (prompt + Word/text) into a requirements spec."""

from __future__ import annotations

import io

import pytest

from webcoder.errors import IngestError
from webcoder.ingest.ingestor import build_requirements, extract_text


def test_prompt_only():
    req = build_requirements("configure cell throughput", None, None)
    assert "Requirements (prompt)" in req
    assert "configure cell throughput" in req


def test_text_upload_merged_with_prompt():
    req = build_requirements("do X", "rules.txt", b"Rule 1: cap PRB at 80%")
    assert "Requirements (prompt)" in req
    assert "from rules.txt" in req
    assert "cap PRB at 80%" in req


def test_docx_extraction():
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("Throughput guardrail spec")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "PRB"
    table.rows[0].cells[1].text = "80%"
    buf = io.BytesIO()
    document.save(buf)
    text = extract_text("spec.docx", buf.getvalue())
    assert "Throughput guardrail spec" in text
    assert "PRB | 80%" in text


def test_unsupported_type_raises():
    with pytest.raises(IngestError):
        extract_text("image.png", b"\x89PNG")


def test_empty_requirements_raises():
    with pytest.raises(IngestError):
        build_requirements("", None, None)
