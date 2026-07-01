"""SimulatedAgent — a deterministic, offline stand-in for a real coding CLI.

Mirrors RCALibrary's ``SimulatedAIEngine``: no network, no secret, no Docker — the
free default (``WC_AGENT=simulated``) so the whole pipeline is testable and the app
runs out of the box. It exercises the SAME machinery a real agent would: the git
changed-file differ, the streamed-event surface, the clarify contract, and the
placeholder-filling / verify sentinel convention.

Behaviour by pass:
- clarify: interactive first turn -> one canned question (no change); afterwards none.
  Hands-free -> never asks (req 5, structural).
- build: fill every ``<<WEBCODER:...>>`` placeholder in the template + write a
  generated ``generated/config_script.py``; report changes via the git differ.
- review: return a benign finding (no change).
- fix: append a note to the generated script (a small, real change).
"""

from __future__ import annotations

import re
import threading
from pathlib import Path

from ..jobs.store import SessionStore
from .base import (
    AgentEvent,
    AgentInfo,
    AgentRequest,
    AgentResult,
    ClarifyQuestion,
    CodingAgent,
    Mode,
    PassKind,
    StreamCb,
)
from .changed_files import changed_files

# The placeholder sentinel the harness teaches agents to fill; verify.py later asserts
# none survive in the delivered repo.
SENTINEL_RE = re.compile(r"<<WEBCODER:([^>]*)>>")

_TEXT_SUFFIXES = {".py", ".md", ".txt", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".json",
                  ".sh", ".env", ".rst"}
_EXCLUDE_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def _prompt_slug(prompt: str, limit: int = 200) -> str:
    text = " ".join((prompt or "").split())
    return text[:limit]


class SimulatedAgent(CodingAgent):
    key = "simulated"

    def __init__(self, ttl_s: int = 1800, max_turns: int = 12):
        self._store = SessionStore(ttl_s=ttl_s, max_turns=max_turns)
        # Independent reviewer fan-out calls run() from several threads at once; guard
        # the (non-thread-safe) session store.
        self._lock = threading.Lock()

    def info(self) -> AgentInfo:
        return AgentInfo(
            key=self.key,
            name="Simulated (offline)",
            description="Deterministic offline agent — no secret, Docker, or network. The free default.",
            needs_secret=False,
        )

    # -- entry point ----------------------------------------------------------
    def run(self, req: AgentRequest, runner: object | None = None,
            stream_cb: StreamCb | None = None) -> AgentResult:
        with self._lock:
            sid, st = self._store.begin(req.session_id, {"clarify_turns": 0})
        emit = stream_cb or (lambda e: None)
        if req.kind == PassKind.CLARIFY:
            return self._clarify(req, sid, st, emit)
        if req.kind == PassKind.REVIEW:
            return self._review(req, sid, emit)
        if req.kind == PassKind.FIX:
            return self._fix(req, sid, emit)
        return self._build(req, sid, emit)

    # -- passes ---------------------------------------------------------------
    def _clarify(self, req: AgentRequest, sid: str, st: dict, emit: StreamCb) -> AgentResult:
        st["clarify_turns"] += 1
        emit(AgentEvent(type="assistant", text="Reviewing requirements for gaps…"))
        # Hands-free never asks; interactive asks once, then proceeds.
        if req.mode == Mode.INTERACTIVE and st["clarify_turns"] == 1:
            q = ClarifyQuestion(
                id="target_env",
                question="Which target environment should the generated scripts assume "
                         "(lab, staging, or production)?",
                options=["lab", "staging", "production"],
            )
            emit(AgentEvent(type="question", text=q.question))
            return AgentResult(session_id=sid, output="1 clarification needed.", questions=[q])
        emit(AgentEvent(type="assistant", text="Requirements are clear; proceeding."))
        return AgentResult(session_id=sid, output="No clarifications needed.")

    def _build(self, req: AgentRequest, sid: str, emit: StreamCb) -> AgentResult:
        ws = Path(req.workspace)
        emit(AgentEvent(type="assistant", text="Generating configuration scripts from the spec…"))

        filled = self._fill_placeholders(ws, req.prompt, emit)

        gen_dir = ws / "generated"
        gen_dir.mkdir(parents=True, exist_ok=True)
        script = gen_dir / "config_script.py"
        script.write_text(self._script_body(req.prompt), encoding="utf-8")
        emit(AgentEvent(type="tool_use", tool="write", text="generated/config_script.py"))

        changed = changed_files(ws)
        emit(AgentEvent(type="result",
                        text=f"Build complete: {len(changed)} file(s) changed, "
                             f"{filled} placeholder(s) filled."))
        return AgentResult(session_id=sid, output="Generated configuration scripts.",
                           changed_files=changed, exit_ok=True)

    def _review(self, req: AgentRequest, sid: str, emit: StreamCb) -> AgentResult:
        lens = req.reviewer_persona or "quality"
        emit(AgentEvent(type="assistant", text=f"Reviewing generated code ({lens} lens)…"))
        finding = (f"[{lens}] No blocking issues. Suggestion: add a module docstring to "
                   "generated/config_script.py.")
        emit(AgentEvent(type="result", text=finding))
        return AgentResult(session_id=sid, output=finding, exit_ok=True)

    def _fix(self, req: AgentRequest, sid: str, emit: StreamCb) -> AgentResult:
        ws = Path(req.workspace)
        script = ws / "generated" / "config_script.py"
        if script.is_file():
            body = script.read_text(encoding="utf-8")
            if "Reviewed by WebCoder harness" not in body:
                script.write_text(body + "\n# Reviewed by WebCoder harness.\n", encoding="utf-8")
                emit(AgentEvent(type="tool_use", tool="edit", text="generated/config_script.py"))
        changed = changed_files(ws)
        return AgentResult(session_id=sid, output="Applied review fixes.",
                           changed_files=changed, exit_ok=True)

    # -- helpers --------------------------------------------------------------
    def _fill_placeholders(self, ws: Path, prompt: str, emit: StreamCb) -> int:
        count = 0
        for p in ws.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in _TEXT_SUFFIXES:
                continue
            if any(part in _EXCLUDE_DIRS for part in p.relative_to(ws).parts):
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if "<<WEBCODER:" not in text:
                continue

            def _repl(m: re.Match) -> str:
                nonlocal count
                count += 1
                desc = m.group(1).strip() or "generated"
                return f"# [webcoder] {desc}: implemented per spec"

            new = SENTINEL_RE.sub(_repl, text)
            if new != text:
                p.write_text(new, encoding="utf-8")
                emit(AgentEvent(type="tool_use", tool="edit", text=p.relative_to(ws).as_posix()))
        return count

    def _script_body(self, prompt: str) -> str:
        return (
            '"""Network configuration script generated by WebCoder (simulated agent).\n\n'
            f"Spec: {_prompt_slug(prompt)}\n"
            '"""\n\n'
            "from __future__ import annotations\n\n\n"
            "def apply_configuration() -> dict:\n"
            '    """Placeholder implementation. A real agent fills this from the template\n'
            '    env libraries and the spec."""\n'
            '    return {"status": "ok", "applied": True}\n\n\n'
            'if __name__ == "__main__":\n'
            "    print(apply_configuration())\n"
        )
