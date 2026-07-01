"""P5 — ClaudeCodeAgent argv/secret/parse wiring, exercised with a fake runner.

No Node, Docker, or network: a FakeRunner captures the RunSpec, simulates the CLI's
stream-json output, and (optionally) writes a file so the git changed-file differ runs
for real.
"""

from __future__ import annotations

from types import SimpleNamespace

from webcoder.agents.base import AgentRequest, Mode, PassKind
from webcoder.agents.changed_files import init_baseline
from webcoder.agents.claude_code import ClaudeCodeAgent
from webcoder.runner.base import RunResult


class FakeRunner:
    def __init__(self, lines, write=None):
        self.lines = lines
        self.write = write  # (relpath, content) written into cwd to exercise the differ
        self.spec = None

    def run(self, spec, on_line=None):
        self.spec = spec
        if self.write:
            rel, content = self.write
            target = spec.cwd / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        for ln in self.lines:
            if on_line:
                on_line("stdout", ln)
        return RunResult(exit_code=0)


def _settings(**kw):
    base = {"anthropic_api_key": "sk-ant-TESTKEY", "model": ""}
    base.update(kw)
    return SimpleNamespace(**base)


def _ws(tmp_path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    (ws / "REQUIREMENTS.md").write_text("do the thing\n", encoding="utf-8")
    init_baseline(ws)
    return ws


def test_build_pass_argv_and_secret_and_changed_files(tmp_path):
    ws = _ws(tmp_path)
    runner = FakeRunner(
        lines=[
            '{"type":"system","session_id":"s1"}',
            '{"type":"result","subtype":"success","is_error":false,"session_id":"s1","result":"built"}',
        ],
        write=("generated/out.py", "x = 1\n"),
    )
    agent = ClaudeCodeAgent(_settings(model="claude-opus-4-8"))
    res = agent.run(AgentRequest(workspace=ws, prompt="", kind=PassKind.BUILD), runner)

    # argv is autonomous, streaming, and carries the resolved model.
    argv = runner.spec.argv
    assert argv[0] == "claude" and "-p" in argv
    assert "--dangerously-skip-permissions" in argv
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert argv[argv.index("--model") + 1] == "claude-opus-4-8"
    # secret goes through RunSpec.env (the runner injects it), never the API.
    assert runner.spec.env["ANTHROPIC_API_KEY"] == "sk-ant-TESTKEY"
    # results parsed + git differ picked up the written file.
    assert res.exit_ok is True
    assert res.session_id == "s1"
    assert "generated/out.py" in res.changed_files


def test_clarify_pass_surfaces_questions(tmp_path):
    ws = _ws(tmp_path)
    runner = FakeRunner(lines=[
        '{"type":"assistant","message":{"content":[{"type":"text","text":"@@CLARIFY@@ lab or prod?"}]}}',
        '{"type":"result","subtype":"success","is_error":false,"result":"asked"}',
    ])
    agent = ClaudeCodeAgent(_settings())
    res = agent.run(
        AgentRequest(workspace=ws, prompt="", kind=PassKind.CLARIFY, mode=Mode.INTERACTIVE), runner
    )
    assert len(res.questions) == 1
    assert "prod" in res.questions[0].question
    # The clarify prompt instructs the CLI to use the @@CLARIFY@@ channel.
    assert "@@CLARIFY@@" in runner.spec.argv[runner.spec.argv.index("-p") + 1]


def test_error_result_marks_pass_failed(tmp_path):
    ws = _ws(tmp_path)
    runner = FakeRunner(lines=['{"type":"result","is_error":true,"result":"boom"}'])
    agent = ClaudeCodeAgent(_settings())
    res = agent.run(AgentRequest(workspace=ws, prompt="", kind=PassKind.BUILD), runner)
    assert res.exit_ok is False
