"""Independent reviewer fan-out — the source of "more reviewers = higher effort".

Each persona in the effort plan becomes a *fresh, independent* agent review pass over
the committed diff (no shared session with the build or with each other), run
concurrently. Findings are collected and handed to a single consolidation fix pass.
A finding line starting with ``BLOCKER:`` marks a must-fix issue.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable

# run_review(persona) -> the reviewer's findings text.
RunReview = Callable[[str], Awaitable[str]]


def is_blocker(finding: str) -> bool:
    return "BLOCKER:" in (finding or "")


async def fan_out_reviews(run_review: RunReview, personas: list[str]) -> list[str]:
    """Run one independent review pass per persona concurrently; return their findings.

    A reviewer that errors is dropped (its exception is swallowed) so one bad pass
    never sinks the round — mirrors the "never 500" ethos.
    """
    if not personas:
        return []
    results = await asyncio.gather(
        *(run_review(p) for p in personas), return_exceptions=True
    )
    return [r for r in results if isinstance(r, str)]


def consolidate(findings: list[str]) -> str:
    """Merge reviewer findings into one instruction block for the fix pass."""
    if not findings:
        return ""
    lines = ["The following independent reviews were produced. Address every BLOCKER "
             "and apply reasonable non-blocking suggestions:\n"]
    for i, f in enumerate(findings, 1):
        lines.append(f"--- Review {i} ---\n{f}\n")
    return "\n".join(lines)
