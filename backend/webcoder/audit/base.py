"""Audit interfaces. The job manager emits one ``AuditEvent`` per job.

Input *keys* / metadata are recorded by default, never the raw prompt text or any
secret — mirrors RCALibrary's "record input keys, not values" rule.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class AuditEvent(BaseModel):
    event_type: str = "job_run"
    principal_subject: str = "guest"
    job_id: str | None = None
    agent: str | None = None
    effort: str | None = None
    template_id: str | None = None
    interactive: bool | None = None
    status: str = "ok"
    duration_ms: float | None = None
    timestamp: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class AuditLogger(Protocol):
    def emit(self, event: AuditEvent) -> None:  # noqa: D401
        ...
