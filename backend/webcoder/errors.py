"""Domain exceptions + FastAPI exception handlers.

Keeping these in one place lets the orchestration layer raise meaningful errors that
the API maps to HTTP status codes, without importing FastAPI. Mirrors RCALibrary's
``errors.py``: the app never leaks a raw 500 stack — every domain error has a handler.
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse


class WebCoderError(Exception):
    """Base class for all WebCoder domain errors."""


class JobNotFoundError(WebCoderError):
    pass


class TemplateNotFoundError(WebCoderError):
    pass


class InvalidJobStateError(WebCoderError):
    """An operation was attempted in a job state that does not allow it.

    e.g. submitting clarification answers when the job is not ``awaiting_input``, or
    downloading before the job is ``done``. Carries a suggested HTTP status.
    """

    def __init__(self, message: str, status_code: int = 409):
        self.status_code = status_code
        super().__init__(message)


class IngestError(WebCoderError):
    """An uploaded document could not be parsed into text."""


class AgentError(WebCoderError):
    """The coding agent failed to run (bad invocation, auth failure, nonzero exit)."""


def register_exception_handlers(app) -> None:
    """Attach handlers that translate domain errors into HTTP responses."""

    @app.exception_handler(JobNotFoundError)
    async def _job_not_found(_: Request, exc: JobNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(TemplateNotFoundError)
    async def _template_not_found(_: Request, exc: TemplateNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(InvalidJobStateError)
    async def _invalid_state(_: Request, exc: InvalidJobStateError):
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})

    @app.exception_handler(IngestError)
    async def _ingest(_: Request, exc: IngestError):
        return JSONResponse(status_code=422, content={"detail": f"Could not read document: {exc}"})

    @app.exception_handler(AgentError)
    async def _agent(_: Request, exc: AgentError):
        return JSONResponse(status_code=502, content={"detail": f"Coding agent error: {exc}"})
