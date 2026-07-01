"""LocalJobRunner — run an agent argv as a host subprocess, streaming its output.

Used by offline tests and for debugging a CLI on a host that already has Node 22. The
provided ``env`` (e.g. the agent secret) is layered over the parent environment.
"""

from __future__ import annotations

from .base import JobRunner, LineCb, RunResult, RunSpec
from .proc import run_process


class LocalJobRunner(JobRunner):
    def run(self, spec: RunSpec, on_line: LineCb | None = None) -> RunResult:
        return run_process(
            spec.argv, cwd=spec.cwd, env=spec.env, timeout_s=spec.timeout_s, on_line=on_line
        )
