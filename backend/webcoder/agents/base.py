"""The pluggable CodingAgent seam.

Mirrors RCALibrary's ``Solution`` interface: the job manager never branches on which
agent is active — it looks the agent up in a registry and calls ``run``. One ``run``
method covers every pass (clarify / build / review / fix); the *kind* + *extra_prompt*
+ *reviewer_persona* select behaviour, so the effort ladder is **data** (a list of
passes) rather than code branches.

``run`` is synchronous and subprocess-shaped: real adapters build an in-container argv
and hand it to an injected ``JobRunner`` (so they never import Docker and stay unit-
testable). The job manager runs ``run`` in a worker thread. Adapters receive a
``session_id`` in and always return one out, which threads the clarify loop and the
review->fix loop through one agent conversation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional


class PassKind(str, Enum):
    CLARIFY = "clarify"
    BUILD = "build"
    REVIEW = "review"
    FIX = "fix"


class Mode(str, Enum):
    HANDS_FREE = "hands_free"
    INTERACTIVE = "interactive"


@dataclass
class ClarifyQuestion:
    id: str
    question: str
    options: list[str] = field(default_factory=list)


@dataclass
class AgentRequest:
    workspace: Path
    prompt: str
    kind: PassKind = PassKind.BUILD
    mode: Mode = Mode.HANDS_FREE
    model: Optional[str] = None
    allow_all: bool = True
    skills_dir: Optional[Path] = None  # harness skills mounted/copied for this pass
    session_id: Optional[str] = None  # resume/thread the same agent conversation
    reviewer_persona: Optional[str] = None  # for REVIEW passes: correctness|security|domain|...
    extra_prompt: Optional[str] = None  # findings to fix, review lens instructions, etc.
    timeout_s: Optional[int] = None


@dataclass
class AgentEvent:
    """One streamed progress event. ``type`` is one of:
    assistant | tool_use | tool_result | question | result | error | log."""

    type: str
    text: str = ""
    tool: Optional[str] = None
    raw: Optional[dict] = None


@dataclass
class AgentResult:
    session_id: str
    output: str = ""
    changed_files: list[str] = field(default_factory=list)
    questions: list[ClarifyQuestion] = field(default_factory=list)
    exit_ok: bool = True
    warnings: list[str] = field(default_factory=list)


@dataclass
class AgentInfo:
    key: str
    name: str
    description: str
    needs_secret: bool


StreamCb = Callable[[AgentEvent], None]


class CodingAgent(ABC):
    key: str = ""

    @abstractmethod
    def info(self) -> AgentInfo: ...

    @abstractmethod
    def run(
        self,
        req: AgentRequest,
        runner: object | None = None,
        stream_cb: StreamCb | None = None,
    ) -> AgentResult:
        """Execute one pass in ``req.workspace``. ``runner`` is a ``JobRunner`` used by
        real adapters to exec a CLI (the simulated agent ignores it)."""
        ...
