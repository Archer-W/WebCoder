"""JobRunner — the seam that executes an agent's argv and streams its output.

Real CodingAgent adapters build an argv + env and hand it to a ``JobRunner``; the
runner decides *where* it executes: ``LocalJobRunner`` on the host (offline tests, or
a host that already has the CLI + Node 22), ``DockerJobRunner`` in a per-job sandbox
container (production; P5). Keeping this separate from the adapters means the adapters
never import Docker and stay pure/unit-testable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Optional

# (stream_name, line) — stream_name is "stdout" | "stderr".
LineCb = Callable[[str, str], None]


@dataclass
class RunSpec:
    argv: list[str]
    cwd: Path
    env: Mapping[str, str] = field(default_factory=dict)
    timeout_s: Optional[int] = None


@dataclass
class RunResult:
    exit_code: int
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


class JobRunner(ABC):
    @abstractmethod
    def run(self, spec: RunSpec, on_line: LineCb | None = None) -> RunResult:
        """Execute ``spec.argv`` in ``spec.cwd`` with ``spec.env``, streaming each output
        line to ``on_line``. Blocks until the process exits or ``timeout_s`` elapses."""
        ...
