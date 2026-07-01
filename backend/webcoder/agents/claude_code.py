"""ClaudeCodeAgent — drives the Claude Code CLI headless (dev agent).

Builds a path-free in-container argv (the JobRunner sets the working directory: the
host workspace for ``LocalJobRunner``, ``/work`` for ``DockerJobRunner``), streams
``--output-format stream-json``, and runs fully autonomously
(``--dangerously-skip-permissions``) so no permission prompt ever reaches a user
(req 6). Skills + instructions are already staged in the workspace (``.claude/skills``,
``AGENTS.md``). The secret (``ANTHROPIC_API_KEY``) is passed via ``RunSpec.env`` and
injected by the runner — never surfaced to the frontend.

Flags marked ⚠ should be confirmed against ``claude --help`` for the installed version;
they are isolated in ``_flags`` so a drift is a one-line fix.
"""

from __future__ import annotations

import uuid

from ..errors import AgentError
from .base import AgentInfo, AgentRequest, AgentResult, CodingAgent, StreamCb
from .changed_files import changed_files as compute_changed_files
from .prompts import compose_prompt
from .stream import ClaudeStreamParser


class ClaudeCodeAgent(CodingAgent):
    key = "claude_code"

    def __init__(self, settings):
        self._settings = settings

    def info(self) -> AgentInfo:
        return AgentInfo(
            key=self.key,
            name="Claude Code CLI",
            description="Anthropic Claude Code, run headless in a sandbox container (dev agent).",
            needs_secret=True,
        )

    # -- entry point ----------------------------------------------------------
    def run(self, req: AgentRequest, runner: object | None = None,
            stream_cb: StreamCb | None = None) -> AgentResult:
        if runner is None:
            raise AgentError("claude_code requires a JobRunner")
        from ..runner.base import RunSpec  # local import to avoid a hard runner dependency

        token = self._settings.anthropic_api_key
        parser = ClaudeStreamParser(stream_cb, secrets=[token])
        argv = self._build_argv(req)
        spec = RunSpec(argv=argv, cwd=req.workspace, env=self._secret_env(), timeout_s=req.timeout_s)

        result = runner.run(spec, on_line=parser.feed_line)

        st = parser.state
        session_id = st.session_id or req.session_id or uuid.uuid4().hex
        warnings: list[str] = []
        exit_ok = result.ok and (st.exit_ok is not False)
        if result.timed_out:
            exit_ok = False
            warnings.append("timeout")
        if not result.ok and st.error is None:
            warnings.append(f"exit_code={result.exit_code}")

        changed = compute_changed_files(req.workspace)
        return AgentResult(
            session_id=session_id,
            output=st.output or (st.error or ""),
            changed_files=changed,
            questions=st.questions,
            exit_ok=exit_ok,
            warnings=warnings,
        )

    # -- command construction --------------------------------------------------
    def _build_argv(self, req: AgentRequest) -> list[str]:
        argv = ["claude", "-p", compose_prompt(req), *self._flags(req)]
        model = req.model or self._settings.model
        if model:
            argv += ["--model", model]
        if req.session_id:
            argv += ["--resume", req.session_id]  # ⚠ verify resume flag/semantics
        return argv

    def _flags(self, req: AgentRequest) -> list[str]:
        # ⚠ Verify against `claude --help`. Autonomy is defense-in-depth: the flag AND
        # the image-baked bypassPermissions settings AND no TTY.
        return [
            "--output-format", "stream-json",
            "--verbose",
            "--dangerously-skip-permissions",
        ]

    def _secret_env(self) -> dict[str, str]:
        token = self._settings.anthropic_api_key
        return {"ANTHROPIC_API_KEY": token} if token else {}
