"""Per-pass prompt composition, shared by the real CLI adapters.

The workspace already carries the detail (``REQUIREMENTS.md``, ``AGENTS.md``, the staged
skills), so the ``-p`` prompt is a short directive keyed on the pass kind rather than a
giant inlined spec.
"""

from __future__ import annotations

from .base import AgentRequest, Mode, PassKind


def compose_prompt(req: AgentRequest) -> str:
    if req.kind == PassKind.CLARIFY:
        if req.mode != Mode.INTERACTIVE:
            return "Make no changes. Reply READY."
        return (
            "Read REQUIREMENTS.md and AGENTS.md in this repo. Only if a requirement is "
            "genuinely ambiguous and blocks you, output one line per question in the form "
            "'@@CLARIFY@@ <question>' and stop, making NO changes. If everything is clear, "
            "make no changes and reply 'READY'. Never ask more than necessary."
        )
    if req.kind == PassKind.REVIEW:
        return req.extra_prompt or (
            "Review the current working tree for defects. Prefix each must-fix issue with "
            "'BLOCKER:'. If there are none, say so plainly. Do not modify any files."
        )
    if req.kind == PassKind.FIX:
        return (
            "Apply the following review findings to the code in this repo, then ensure it "
            "still byte-compiles and any tests pass:\n\n" + (req.extra_prompt or "")
        )
    # BUILD
    return (
        "Implement the requirements in REQUIREMENTS.md, following the rules in AGENTS.md. "
        "Fill every <<WEBCODER:...>> placeholder and add any needed scripts under the "
        "template's package. Do not ask for permission — just proceed to completion."
    )
