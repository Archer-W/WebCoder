"""P3 — effort ladder, verification gate, and harness staging (offline units)."""

from __future__ import annotations

from webcoder.harness.effort import load_ladder, model_for, plan_for
from webcoder.harness.models import EffortLevel
from webcoder.harness.verify import verify_workspace


def test_ladder_scales_reviewers_with_effort():
    assert len(plan_for(EffortLevel.LOW).reviewers) == 0
    assert len(plan_for(EffortLevel.MEDIUM).reviewers) == 2
    assert len(plan_for(EffortLevel.HIGH).reviewers) == 2
    assert len(plan_for(EffortLevel.MAX).reviewers) == 3
    # Higher effort turns on verification + final review + stronger model tier.
    assert plan_for(EffortLevel.LOW).verify is False
    assert plan_for(EffortLevel.MAX).verify is True
    assert plan_for(EffortLevel.MAX).final_review is True
    assert plan_for(EffortLevel.MAX).model_tier == "strongest"


def test_ladder_yaml_override(tmp_path):
    (tmp_path / "ladder.yaml").write_text(
        "max:\n  reviewers: [correctness]\n  fix_rounds: 1\n", encoding="utf-8"
    )
    ladder = load_ladder(tmp_path)
    assert ladder[EffortLevel.MAX].reviewers == ["correctness"]
    assert ladder[EffortLevel.MAX].fix_rounds == 1


def test_model_tier_mapping():
    assert model_for("base", "claude_code") == ""
    assert model_for("strongest", "claude_code") == "claude-opus-4-8"


def test_verify_passes_clean_workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "ok.py").write_text("x = 1\n", encoding="utf-8")
    res = verify_workspace(ws)
    assert res.passed, res.summary


def test_verify_flags_surviving_sentinel(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "conf.py").write_text("HOST = '<<WEBCODER:host>>'\n", encoding="utf-8")
    res = verify_workspace(ws)
    assert not res.passed
    assert "unfilled placeholders" in res.summary


def test_verify_flags_syntax_error(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "broken.py").write_text("def oops(:\n", encoding="utf-8")
    res = verify_workspace(ws)
    assert not res.passed
    assert "compile" in res.summary
