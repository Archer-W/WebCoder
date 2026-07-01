"""CopilotAgent — drives the GitHub Copilot CLI headless (prod agent).

Same shape as ``ClaudeCodeAgent``: a path-free autonomous argv the runner executes in
the sandbox container, plain-text output collected line-by-line, the ``@@CLARIFY@@``
channel for interactive questions, and git as the source of truth for changed files.
Swapping dev→prod is exactly ``WC_AGENT=copilot`` + ``WC_COPILOT_GITHUB_TOKEN`` — same
image, runner, pipeline, and harness.

Autonomy flags (marked ⚠) are isolated in ``_flags`` — verify against ``copilot --help``
for the installed version. The PAT must carry the "Copilot Requests" permission.
"""

from __future__ import annotations

import uuid

from ..errors import AgentError
from .base import AgentInfo, AgentRequest, AgentResult, CodingAgent, StreamCb
from .changed_files import changed_files as compute_changed_files
from .prompts import compose_prompt
from .stream import PlainStreamParser


class CopilotAgent(CodingAgent):
    key = "copilot"

    def __init__(self, settings):
        self._settings = settings

    def info(self) -> AgentInfo:
        return AgentInfo(
            key=self.key,
            name="GitHub Copilot CLI",
            description="GitHub Copilot CLI, run headless in a sandbox container (prod agent).",
            needs_secret=True,
        )

    def run(self, req: AgentRequest, runner: object | None = None,
            stream_cb: StreamCb | None = None) -> AgentResult:
        if runner is None:
            raise AgentError("copilot requires a JobRunner")
        from ..runner.base import RunSpec

        token = self._settings.copilot_github_token
        parser = PlainStreamParser(stream_cb, secrets=[token])
        spec = RunSpec(argv=self._build_argv(req), cwd=req.workspace,
                       env=self._secret_env(), timeout_s=req.timeout_s)

        result = runner.run(spec, on_line=parser.feed_line)

        st = parser.state
        session_id = st.session_id or req.session_id or uuid.uuid4().hex
        warnings: list[str] = []
        exit_ok = result.ok
        if result.timed_out:
            warnings.append("timeout")
        if not result.ok:
            warnings.append(f"exit_code={result.exit_code}")

        changed = compute_changed_files(req.workspace)
        return AgentResult(
            session_id=session_id,
            output=st.output,
            changed_files=changed,
            questions=st.questions,
            exit_ok=exit_ok,
            warnings=warnings,
        )

    # -- command construction --------------------------------------------------
    def _build_argv(self, req: AgentRequest) -> list[str]:
        argv = ["copilot", "-p", compose_prompt(req), *self._flags()]
        model = req.model or self._settings.model
        if model:
            argv += ["--model", model]  # ⚠ verify --model value format for copilot
        return argv

    def _flags(self) -> list[str]:
        # ⚠ Verify against `copilot --help`. Autonomy + never-pause: relies on
        # --allow-all-tools (+ --no-ask-user) AND the image-baked allow-all config AND no
        # TTY. Interactive questions use the @@CLARIFY@@ channel, not a native pause.
        return ["--allow-all-tools", "--no-ask-user"]

    def _secret_env(self) -> dict[str, str]:
        token = self._settings.copilot_github_token
        return {"COPILOT_GITHUB_TOKEN": token, "GH_TOKEN": token} if token else {}
