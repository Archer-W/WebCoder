"""P6 — CopilotAgent argv/secret/parse wiring, exercised with a fake runner."""

from __future__ import annotations

from types import SimpleNamespace

from webcoder.agents.base import AgentRequest, Mode, PassKind
from webcoder.agents.changed_files import init_baseline
from webcoder.agents.copilot import CopilotAgent
from webcoder.runner.base import RunResult


class FakeRunner:
    def __init__(self, lines, write=None):
        self.lines = lines
        self.write = write
        self.spec = None

    def run(self, spec, on_line=None):
        self.spec = spec
        if self.write:
            rel, content = self.write
            (spec.cwd / rel).parent.mkdir(parents=True, exist_ok=True)
            (spec.cwd / rel).write_text(content, encoding="utf-8")
        for ln in self.lines:
            if on_line:
                on_line("stdout", ln)
        return RunResult(exit_code=0)


def _settings(**kw):
    base = {"copilot_github_token": "github_pat_TEST", "model": ""}
    base.update(kw)
    return SimpleNamespace(**base)


def _ws(tmp_path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    (ws / "REQUIREMENTS.md").write_text("do it\n", encoding="utf-8")
    init_baseline(ws)
    return ws


def test_build_argv_secret_and_changed_files(tmp_path):
    ws = _ws(tmp_path)
    runner = FakeRunner(lines=["Generating…", "Done."], write=("generated/out.py", "y = 2\n"))
    agent = CopilotAgent(_settings())
    res = agent.run(AgentRequest(workspace=ws, prompt="", kind=PassKind.BUILD), runner)

    argv = runner.spec.argv
    assert argv[0] == "copilot" and "-p" in argv
    assert "--allow-all-tools" in argv
    assert "--no-ask-user" in argv
    # both token env vars are set for the runner to inject.
    assert runner.spec.env["COPILOT_GITHUB_TOKEN"] == "github_pat_TEST"
    assert runner.spec.env["GH_TOKEN"] == "github_pat_TEST"
    assert res.exit_ok is True
    assert "generated/out.py" in res.changed_files


def test_clarify_channel(tmp_path):
    ws = _ws(tmp_path)
    runner = FakeRunner(lines=["@@CLARIFY@@ which band, n78 or n79?"])
    agent = CopilotAgent(_settings())
    res = agent.run(
        AgentRequest(workspace=ws, prompt="", kind=PassKind.CLARIFY, mode=Mode.INTERACTIVE), runner
    )
    assert len(res.questions) == 1
    assert "band" in res.questions[0].question


def test_nonzero_exit_marks_failed(tmp_path):
    ws = _ws(tmp_path)

    class BadRunner(FakeRunner):
        def run(self, spec, on_line=None):
            super().run(spec, on_line)
            return RunResult(exit_code=1)

    agent = CopilotAgent(_settings())
    res = agent.run(AgentRequest(workspace=ws, prompt="", kind=PassKind.BUILD),
                    BadRunner(lines=["boom"]))
    assert res.exit_ok is False
    assert any("exit_code" in w for w in res.warnings)
