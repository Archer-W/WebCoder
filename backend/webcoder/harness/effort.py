"""The effort ladder — the one knob the user turns (req 4).

An ``EffortPlan`` is *data*: which independent reviewers to fan out (persona list),
how many fix rounds, whether to run a whole-repo final review, whether to be
plan-driven, the model tier, and whether to verify. The job manager reads the plan and
runs the passes — there are no per-level code branches.

Independence comes from the backend: each reviewer persona is a **fresh agent session**
over the committed diff (true independence), not a prompt suggestion. superpowers
skills supply the in-agent discipline (TDD, self-review, systematic-debugging,
verification). "More reviewers = higher effort" is literally the length of
``reviewers`` here.

Defaults below are overridable by a ``ladder.yaml`` in ``WC_HARNESS_DIR`` so ops can
retune without a code change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .models import EffortLevel


@dataclass(frozen=True)
class EffortPlan:
    level: EffortLevel
    reviewers: list[str] = field(default_factory=list)  # personas -> independent passes
    fix_rounds: int = 0
    final_review: bool = False
    plan_driven: bool = False
    model_tier: str = "base"  # base | strong | strongest
    verify: bool = True


_DEFAULT_LADDER: dict[EffortLevel, EffortPlan] = {
    EffortLevel.LOW: EffortPlan(
        EffortLevel.LOW, reviewers=[], fix_rounds=0, final_review=False,
        plan_driven=False, model_tier="base", verify=False,
    ),
    EffortLevel.MEDIUM: EffortPlan(
        EffortLevel.MEDIUM, reviewers=["spec", "quality"], fix_rounds=1, final_review=False,
        plan_driven=False, model_tier="base", verify=True,
    ),
    EffortLevel.HIGH: EffortPlan(
        EffortLevel.HIGH, reviewers=["correctness", "quality"], fix_rounds=2, final_review=True,
        plan_driven=True, model_tier="strong", verify=True,
    ),
    EffortLevel.MAX: EffortPlan(
        EffortLevel.MAX, reviewers=["correctness", "security", "domain"], fix_rounds=3,
        final_review=True, plan_driven=True, model_tier="strongest", verify=True,
    ),
}

# Model tier -> per-agent model name. The adapters map these to real CLI --model values
# (P5/P6); an empty string means "use the adapter's default". Kept here so the ladder is
# the single source of truth for "higher effort -> stronger model".
MODEL_TIERS: dict[str, dict[str, str]] = {
    "base": {"claude_code": "", "copilot": ""},
    "strong": {"claude_code": "claude-sonnet-4-5", "copilot": "claude-sonnet-4.5"},
    "strongest": {"claude_code": "claude-opus-4-8", "copilot": "claude-opus-4.7"},
}


def _plan_from_dict(level: EffortLevel, d: dict) -> EffortPlan:
    base = _DEFAULT_LADDER[level]
    return EffortPlan(
        level=level,
        reviewers=[str(p) for p in d.get("reviewers", base.reviewers)],
        fix_rounds=int(d.get("fix_rounds", base.fix_rounds)),
        final_review=bool(d.get("final_review", base.final_review)),
        plan_driven=bool(d.get("plan_driven", base.plan_driven)),
        model_tier=str(d.get("model_tier", base.model_tier)),
        verify=bool(d.get("verify", base.verify)),
    )


def load_ladder(harness_dir: Path | None = None) -> dict[EffortLevel, EffortPlan]:
    """The ladder, optionally overridden by ``<harness_dir>/ladder.yaml``."""
    ladder = dict(_DEFAULT_LADDER)
    if harness_dir is None:
        return ladder
    path = Path(harness_dir) / "ladder.yaml"
    if not path.is_file():
        return ladder
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - a bad override must not break the app
        return ladder
    for key, d in (data.items() if isinstance(data, dict) else []):
        lvl = EffortLevel.coerce(key)
        if isinstance(d, dict):
            ladder[lvl] = _plan_from_dict(lvl, d)
    return ladder


def plan_for(level: EffortLevel, harness_dir: Path | None = None) -> EffortPlan:
    return load_ladder(harness_dir).get(level, _DEFAULT_LADDER[EffortLevel.MEDIUM])


def model_for(tier: str, agent_key: str) -> str:
    return MODEL_TIERS.get(tier, {}).get(agent_key, "")
