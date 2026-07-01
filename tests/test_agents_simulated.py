"""P1 — SimulatedAgent + git changed-file differ (offline, no I/O beyond a temp dir)."""

from __future__ import annotations

from webcoder.agents.base import AgentRequest, Mode, PassKind
from webcoder.agents.changed_files import init_baseline
from webcoder.agents.simulated import SimulatedAgent


def _mk_workspace(tmp_path):
    ws = tmp_path / "workspace"
    ws.mkdir()
    # A template file carrying a placeholder sentinel, plus a plain file.
    (ws / "settings.py").write_text(
        "HOST = '<<WEBCODER:target host>>'\nPORT = 8080\n", encoding="utf-8"
    )
    (ws / "README.md").write_text("# template\n", encoding="utf-8")
    init_baseline(ws)
    return ws


def test_build_fills_placeholder_and_reports_changes(tmp_path):
    ws = _mk_workspace(tmp_path)
    events = []
    agent = SimulatedAgent()
    res = agent.run(
        AgentRequest(workspace=ws, prompt="Configure the RAN cell throughput guardrails",
                     kind=PassKind.BUILD),
        stream_cb=events.append,
    )
    assert res.exit_ok
    # Placeholder was filled (no sentinel survives) and a script was generated.
    assert "<<WEBCODER:" not in (ws / "settings.py").read_text()
    assert (ws / "generated" / "config_script.py").is_file()
    # Git differ reports both the edited file and the new generated script.
    assert "settings.py" in res.changed_files
    assert "generated/config_script.py" in res.changed_files
    # It streamed progress events.
    assert any(e.type == "result" for e in events)


def test_clarify_interactive_asks_once_then_proceeds(tmp_path):
    ws = _mk_workspace(tmp_path)
    agent = SimulatedAgent()
    r1 = agent.run(AgentRequest(workspace=ws, prompt="p", kind=PassKind.CLARIFY,
                                mode=Mode.INTERACTIVE, session_id="job-1"))
    assert len(r1.questions) == 1
    assert r1.questions[0].id == "target_env"
    # Same session, second clarify turn -> proceeds with no questions.
    r2 = agent.run(AgentRequest(workspace=ws, prompt="p", kind=PassKind.CLARIFY,
                                mode=Mode.INTERACTIVE, session_id=r1.session_id))
    assert r2.questions == []


def test_clarify_hands_free_never_asks(tmp_path):
    ws = _mk_workspace(tmp_path)
    agent = SimulatedAgent()
    r = agent.run(AgentRequest(workspace=ws, prompt="p", kind=PassKind.CLARIFY,
                               mode=Mode.HANDS_FREE))
    assert r.questions == []


def test_review_then_fix_makes_a_small_change(tmp_path):
    ws = _mk_workspace(tmp_path)
    agent = SimulatedAgent()
    agent.run(AgentRequest(workspace=ws, prompt="p", kind=PassKind.BUILD))
    review = agent.run(AgentRequest(workspace=ws, prompt="p", kind=PassKind.REVIEW,
                                    reviewer_persona="correctness"))
    assert "correctness" in review.output
    fix = agent.run(AgentRequest(workspace=ws, prompt="p", kind=PassKind.FIX,
                                 extra_prompt=review.output))
    assert fix.exit_ok
    assert "Reviewed by WebCoder harness" in (ws / "generated" / "config_script.py").read_text()
