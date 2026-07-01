"""P5 — Claude Code stream-json parser + secret masking (offline)."""

from __future__ import annotations

from webcoder.agents.stream import ClaudeStreamParser, mask_secrets


def _feed(parser, lines):
    for ln in lines:
        parser.feed_line("stdout", ln)


def test_parses_session_output_and_tool_events():
    events = []
    p = ClaudeStreamParser(events.append)
    _feed(p, [
        '{"type":"system","subtype":"init","session_id":"sess-123"}',
        '{"type":"assistant","message":{"content":[{"type":"text","text":"Working on it"}]}}',
        '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Write","input":{"path":"x.py"}}]}}',
        '{"type":"result","subtype":"success","is_error":false,"session_id":"sess-123","result":"Done."}',
    ])
    assert p.state.session_id == "sess-123"
    assert p.state.exit_ok is True
    assert "Working on it" in p.state.output
    assert "Done." in p.state.output
    assert any(e.type == "tool_use" and e.tool == "Write" for e in events)


def test_harvests_clarify_questions():
    events = []
    p = ClaudeStreamParser(events.append)
    _feed(p, [
        '{"type":"assistant","message":{"content":[{"type":"text","text":"@@CLARIFY@@ Which environment: lab or prod?"}]}}',
        '{"type":"result","subtype":"success","is_error":false,"result":"asked"}',
    ])
    assert len(p.state.questions) == 1
    assert "environment" in p.state.questions[0].question
    assert any(e.type == "question" for e in events)


def test_error_result_marks_not_ok():
    p = ClaudeStreamParser()
    _feed(p, ['{"type":"result","subtype":"error_max_turns","is_error":true,"result":"hit limit"}'])
    assert p.state.exit_ok is False
    assert "limit" in (p.state.error or "")


def test_non_json_line_is_a_log_event_not_a_crash():
    events = []
    p = ClaudeStreamParser(events.append)
    p.feed_line("stdout", "npm warn: some banner line")
    assert any(e.type == "log" for e in events)


def test_secret_masking():
    assert mask_secrets("token=sk-ant-abc123 end", ["sk-ant-abc123"]) == "token=*** end"
    # A stderr line carrying the secret is masked before it is emitted.
    events = []
    p = ClaudeStreamParser(events.append, secrets=["sk-ant-XYZ"])
    p.feed_line("stderr", "auth failed for sk-ant-XYZ")
    assert all("sk-ant-XYZ" not in (e.text or "") for e in events)
