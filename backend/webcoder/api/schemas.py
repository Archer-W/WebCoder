"""API request/response DTOs.

Deliberately narrow: the frontend sees only prompt/effort/interactive/template/status/
progress/questions/download. No field here ever carries a secret, a filesystem path,
or a permission prompt (reqs 5 & 6).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# -- meta -------------------------------------------------------------------
class EffortInfo(BaseModel):
    key: str
    name: str
    description: str


class TemplateInfo(BaseModel):
    id: str
    name: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class MetaResponse(BaseModel):
    version: str
    agent: str  # active agent name (claude_code | copilot | simulated) — NOT any secret
    default_effort: str
    effort_levels: list[EffortInfo]
    templates: list[TemplateInfo]
    interactive_supported: bool = True


# -- jobs (populated in P2/P3) ---------------------------------------------
class CreateJobResponse(BaseModel):
    job_id: str


class ClarifyQuestionOut(BaseModel):
    id: str
    question: str
    # Optional suggested choices; the GUI may render them as buttons. Free text always allowed.
    options: list[str] = Field(default_factory=list)


class JobView(BaseModel):
    """Everything the frontend is allowed to know about a job. No internal paths."""

    job_id: str
    status: str  # queued|running|awaiting_input|done|failed|cancelled
    phase: str  # ingest|prepare|clarify|build|review|fix|verify|package|done
    effort: str
    interactive: bool
    template_id: str | None = None
    progress: float = 0.0  # 0..1 best-effort
    message: str = ""
    error: str | None = None
    questions: list[ClarifyQuestionOut] = Field(default_factory=list)
    download_ready: bool = False


class AnswerItem(BaseModel):
    id: str
    answer: str


class AnswersBody(BaseModel):
    answers: list[AnswerItem] = Field(default_factory=list)
