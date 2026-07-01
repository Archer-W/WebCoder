"""Shared harness value types.

``EffortLevel`` is the one knob the user turns in the GUI (req 4). It is a plain
string enum so it round-trips cleanly through the API and the ``ladder.yaml`` config;
the concrete effort->passes mapping lives in ``harness/effort.py`` (P3).
"""

from __future__ import annotations

from enum import Enum


class EffortLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    MAX = "max"

    @classmethod
    def coerce(cls, value: object, default: "EffortLevel | None" = None) -> "EffortLevel":
        """Best-effort parse; unknown values fall back to ``default`` (or MEDIUM)."""
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            return default or cls.MEDIUM


# One-line description per level, surfaced to the GUI so the user understands the
# quality/latency trade-off. The full behavioural ladder is in effort.py.
EFFORT_DESCRIPTIONS: dict[EffortLevel, str] = {
    EffortLevel.LOW: "Single build pass. Fastest and cheapest; best for throwaway or trivial scripts.",
    EffortLevel.MEDIUM: "Build + one spec review + one quality review with a fix round. Good default.",
    EffortLevel.HIGH: "Adds systematic debugging, two independent reviewers, and a whole-repo final review.",
    EffortLevel.MAX: "Plan-driven, 3+ independent reviewers (correctness/security/domain) + adversarial verification.",
}
