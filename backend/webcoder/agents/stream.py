"""Parse Claude Code's ``--output-format stream-json`` NDJSON into AgentEvents, and
mask secrets out of anything we stream or store.

Claude Code emits one JSON object per line: a ``system`` init (carries session_id),
``assistant`` messages (text + tool_use blocks), ``user`` messages (tool results), and
a final ``result`` (subtype success/error, session_id, usage). We turn text/tool
blocks into streamed events, harvest ``@@CLARIFY@@`` questions (the out-of-band ask
channel a headless CLI lacks natively), and record the final outcome. Changed files are
determined from git afterward — never from the model's self-report.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Iterable

from .base import AgentEvent, ClarifyQuestion, StreamCb

CLARIFY_MARKER = "@@CLARIFY@@"


def mask_secrets(text: str, secrets: Iterable[str]) -> str:
    for s in secrets:
        if s and s in text:
            text = text.replace(s, "***")
    return text


def _short(value, limit: int = 160) -> str:
    try:
        s = value if isinstance(value, str) else json.dumps(value)
    except Exception:  # noqa: BLE001
        s = str(value)
    return s if len(s) <= limit else s[:limit] + "…"


@dataclass
class ParseState:
    session_id: str | None = None
    output_parts: list[str] = field(default_factory=list)
    questions: list[ClarifyQuestion] = field(default_factory=list)
    exit_ok: bool | None = None
    error: str | None = None

    @property
    def output(self) -> str:
        return "\n".join(self.output_parts).strip()


class ClaudeStreamParser:
    """Feed it (stream_name, line) pairs; it emits events and builds ``state``."""

    def __init__(self, emit: StreamCb | None = None, secrets: Iterable[str] | None = None):
        self._emit = emit or (lambda e: None)
        self._secrets = [s for s in (secrets or []) if s]
        self.state = ParseState()

    def feed_line(self, stream_name: str, line: str) -> None:
        line = mask_secrets(line, self._secrets)
        if stream_name == "stderr":
            if line.strip():
                self._emit(AgentEvent(type="log", text=line))
            return
        line = line.strip()
        if not line:
            return
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            self._emit(AgentEvent(type="log", text=line))  # non-JSON banner/log line
            return
        self._handle(obj)

    # -- per-object handling ---------------------------------------------------
    def _handle(self, obj: dict) -> None:
        t = obj.get("type")
        if t == "system":
            sid = obj.get("session_id")
            if sid:
                self.state.session_id = sid
        elif t == "assistant":
            for block in obj.get("message", {}).get("content", []) or []:
                bt = block.get("type")
                if bt == "text":
                    self._handle_text(block.get("text", ""))
                elif bt == "tool_use":
                    self._emit(AgentEvent(type="tool_use", tool=block.get("name"),
                                          text=_short(block.get("input"))))
        elif t == "result":
            self.state.session_id = obj.get("session_id") or self.state.session_id
            is_error = obj.get("is_error")
            subtype = obj.get("subtype")
            self.state.exit_ok = (is_error is False) or (subtype == "success" and not is_error)
            result_text = obj.get("result")
            if isinstance(result_text, str) and result_text.strip():
                self.state.output_parts.append(result_text.strip())
            if is_error:
                self.state.error = obj.get("result") or subtype or "error"
                self._emit(AgentEvent(type="error", text=self.state.error))

    def _handle_text(self, text: str) -> None:
        if not text:
            return
        for ln in text.splitlines():
            if CLARIFY_MARKER in ln:
                _harvest_clarify(self.state, self._emit, ln)
            elif ln.strip():
                self._emit(AgentEvent(type="assistant", text=ln))
        self.state.output_parts.append(text.strip())


def _harvest_clarify(state: ParseState, emit: StreamCb, line: str) -> None:
    q = line.split(CLARIFY_MARKER, 1)[1].strip(" :\t")
    if q:
        qid = f"q{len(state.questions) + 1}"
        state.questions.append(ClarifyQuestion(id=qid, question=q))
        emit(AgentEvent(type="question", text=q))


class PlainStreamParser:
    """Line-oriented parser for CLIs that emit plain text (e.g. Copilot).

    Every stdout line becomes output + a log/question event; ``@@CLARIFY@@`` lines are
    harvested as questions. ``exit_ok`` is left as ``None`` — the adapter derives it from
    the process exit code (git is the source of truth for changed files either way).
    """

    def __init__(self, emit: StreamCb | None = None, secrets: Iterable[str] | None = None):
        self._emit = emit or (lambda e: None)
        self._secrets = [s for s in (secrets or []) if s]
        self.state = ParseState()

    def feed_line(self, stream_name: str, line: str) -> None:
        line = mask_secrets(line, self._secrets)
        if not line.strip():
            return
        if stream_name == "stderr":
            self._emit(AgentEvent(type="log", text=line))
            return
        if CLARIFY_MARKER in line:
            _harvest_clarify(self.state, self._emit, line)
        else:
            self._emit(AgentEvent(type="assistant", text=line))
        self.state.output_parts.append(line)
