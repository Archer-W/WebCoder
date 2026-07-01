"""Compose the agent instruction file staged into a job workspace.

This is where reqs 5 & 6 become concrete for a real CLI: fill every
``<<WEBCODER:...>>`` placeholder, obey the hands-free / interactive contract, and
NEVER ask a human for permission (permissions are preconfigured in the backend). The
same text is written as ``AGENTS.md`` (read by both Claude Code and Copilot) and, for
Copilot, mirrored to ``.github/copilot-instructions.md`` in P6.
"""

from __future__ import annotations

from .effort import EffortPlan

# The out-of-band marker a headless CLI (which lacks a native ask-user tool) uses to
# surface a clarifying question. The adapter parses these lines; the manager routes
# them to the GUI. Interactive mode only.
CLARIFY_MARKER = "@@CLARIFY@@"


def build_instructions(prompt_summary: str, plan: EffortPlan, *, interactive: bool,
                       agent_key: str) -> str:
    lines: list[str] = [
        "# WebCoder agent instructions",
        "",
        "You are generating a network-configuration script repository for a RAN engineer.",
        "Start from the template already present in this workspace and implement the "
        "requirements in `REQUIREMENTS.md`.",
        "",
        "## Hard rules",
        "- Fill EVERY `<<WEBCODER:...>>` placeholder; none may remain in the delivered repo.",
        "- Keep changes within the template's structure; add new script files under a "
        "sensible package rather than rewriting the env libraries.",
        "- Do NOT ask a human for permission or approval to use tools, write files, or run "
        "commands — all permissions are preconfigured. Just proceed.",
        "- Ensure the result byte-compiles and any provided tests pass before finishing.",
        "",
    ]

    if interactive:
        lines += [
            "## Clarifications (interactive mode is ON)",
            "Only if a requirement is genuinely ambiguous and you cannot proceed safely, "
            f"emit a single line `{CLARIFY_MARKER} <your question>` and stop. Otherwise do "
            "not ask anything — proceed hands-free. Never ask more than necessary.",
            "",
        ]
    else:
        lines += [
            "## Hands-free mode is ON",
            "Do not ask any questions. Make reasonable, documented assumptions and proceed "
            "to completion.",
            "",
        ]

    lines += [
        "## Quality bar for this run",
        f"- Effort level: **{plan.level.value}**.",
        f"- {'Plan the work before coding.' if plan.plan_driven else 'Implement directly.'}",
        f"- Independent reviewers that will inspect your diff: "
        f"{', '.join(plan.reviewers) if plan.reviewers else 'none'}.",
        "- Follow the superpowers skills available in this workspace (TDD, self-review, "
        "systematic-debugging, verification-before-completion) as appropriate.",
        "",
        "## Requirements",
        prompt_summary.strip() or "(see REQUIREMENTS.md)",
        "",
    ]
    return "\n".join(lines)


def reviewer_brief(persona: str, changed_files: list[str]) -> str:
    """The instruction handed to one independent reviewer pass."""
    files = "\n".join(f"- {f}" for f in changed_files) or "- (inspect the working tree)"
    lens = {
        "spec": "Does the code meet every requirement in REQUIREMENTS.md, with nothing extra?",
        "quality": "Is the code clear, idiomatic, and maintainable? Any dead code or smells?",
        "correctness": "Are there logic bugs, wrong edge cases, or unsafe assumptions?",
        "security": "Any injection, secret leakage, unsafe file/network ops, or bad defaults?",
        "domain": "Is this valid, safe RAN/network configuration per the spec's intent?",
        "final": "Whole-repo final review before delivery: anything blocking a merge?",
    }.get(persona, "Review the change for defects.")
    return (
        f"Independent review — persona: {persona}.\n{lens}\n\n"
        f"Changed files:\n{files}\n\n"
        "Report findings. Prefix any must-fix issue with `BLOCKER:`. If there are none, "
        "say so plainly."
    )
