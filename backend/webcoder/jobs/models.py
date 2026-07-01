"""Job data model + status/phase enums.

A ``Job`` is the in-memory record the manager drives through the pipeline. It holds
internal fields (workspace/artifact paths, the event bus, the clarify-answer sync
primitive) that never cross the API boundary — ``to_view`` projects only the safe,
frontend-facing subset (reqs 5 & 6).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from ..agents.base import ClarifyQuestion
from ..api.schemas import ClarifyQuestionOut, JobView
from ..harness.models import EffortLevel

if TYPE_CHECKING:  # avoid a runtime import cycle with events.py
    import asyncio

    from ..harness.effort import EffortPlan
    from .events import EventBus


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    AWAITING_INPUT = "awaiting_input"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Phase(str, Enum):
    INGEST = "ingest"
    PREPARE = "prepare"
    CLARIFY = "clarify"
    BUILD = "build"
    REVIEW = "review"
    FIX = "fix"
    VERIFY = "verify"
    PACKAGE = "package"
    DONE = "done"


_TERMINAL = {JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELLED}


@dataclass
class Job:
    id: str
    prompt: str
    effort: EffortLevel
    interactive: bool
    template_id: Optional[str] = None

    status: JobStatus = JobStatus.QUEUED
    phase: Phase = Phase.INGEST
    progress: float = 0.0
    message: str = ""
    error: Optional[str] = None
    questions: list[ClarifyQuestion] = field(default_factory=list)

    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)

    # -- internal (never serialised to the API) --
    upload_name: Optional[str] = None  # raw upload, consumed by the INGEST phase then freed
    upload_data: Optional[bytes] = None
    requirements: str = ""
    workspace: Optional[Path] = None
    skills_dir: Optional[Path] = None  # harness skills staged for the active agent
    effort_plan: "Optional[EffortPlan]" = None
    changed_files: list[str] = field(default_factory=list)
    artifact: Optional[Path] = None
    session_id: Optional[str] = None
    bus: "Optional[EventBus]" = None
    answer_event: "Optional[asyncio.Event]" = None
    answers: dict[str, str] = field(default_factory=dict)

    def touch(self) -> None:
        self.updated = time.time()

    @property
    def is_terminal(self) -> bool:
        return self.status in _TERMINAL

    @property
    def download_ready(self) -> bool:
        return self.status == JobStatus.DONE and self.artifact is not None and self.artifact.is_file()

    def to_view(self) -> JobView:
        return JobView(
            job_id=self.id,
            status=self.status.value,
            phase=self.phase.value,
            effort=self.effort.value,
            interactive=self.interactive,
            template_id=self.template_id,
            progress=round(self.progress, 3),
            message=self.message,
            error=self.error,
            questions=[ClarifyQuestionOut(id=q.id, question=q.question, options=q.options)
                       for q in self.questions],
            download_ready=self.download_ready,
        )
