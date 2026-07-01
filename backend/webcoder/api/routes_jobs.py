"""Job routes — submit a generation job, watch progress (SSE), answer clarifications,
download the result.

The frontend does almost nothing (reqs 5 & 6): it POSTs the prompt/effort/interactive/
template/file, opens the SSE stream, optionally answers questions, and clicks download.
It never sees a permission prompt or a secret.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from ..config import get_settings
from ..deps import get_job_manager
from ..errors import InvalidJobStateError
from ..harness.models import EffortLevel
from .schemas import AnswersBody, CreateJobResponse, JobView

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB spec cap


@router.post("", response_model=CreateJobResponse)
async def create_job(
    prompt: str = Form(""),
    effort: str = Form(""),
    interactive: bool = Form(False),
    template_id: str | None = Form(None),
    file: UploadFile | None = File(None),
):
    settings = get_settings()
    manager = get_job_manager()

    upload_name: str | None = None
    upload_data: bytes | None = None
    if file is not None and file.filename:
        upload_data = await file.read()
        if len(upload_data) > _MAX_UPLOAD_BYTES:
            raise InvalidJobStateError("uploaded document exceeds the 20 MB limit", status_code=413)
        upload_name = file.filename

    if not prompt.strip() and not upload_data:
        raise InvalidJobStateError("provide a prompt or upload a document", status_code=422)

    effort_level = EffortLevel.coerce(effort or settings.default_effort)
    template = (template_id or "").strip() or None

    job = await manager.create(
        prompt=prompt,
        effort=effort_level,
        interactive=interactive,
        template_id=template,
        upload_name=upload_name,
        upload_data=upload_data,
    )
    return CreateJobResponse(job_id=job.id)


@router.get("/{job_id}", response_model=JobView)
def get_job(job_id: str):
    return get_job_manager().get(job_id).to_view()


@router.get("/{job_id}/events")
async def job_events(job_id: str):
    """Server-Sent Events stream of phase/log/status events for one job."""
    job = get_job_manager().get(job_id)
    bus = job.bus

    async def gen():
        if bus is None:  # already finished with no bus -> emit a final snapshot
            yield f"data: {json.dumps(job.to_view().model_dump())}\n\n"
            return
        async for event in bus.subscribe():
            yield f"data: {json.dumps(event)}\n\n"
        # Final snapshot so a client that connected late still learns the outcome.
        yield f"data: {json.dumps({'type': 'final', **job.to_view().model_dump()})}\n\n"

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    return StreamingResponse(gen(), media_type="text/event-stream", headers=headers)


@router.post("/{job_id}/answers", response_model=JobView)
async def submit_answers(job_id: str, body: AnswersBody):
    manager = get_job_manager()
    await manager.submit_answers(job_id, {a.id: a.answer for a in body.answers})
    return manager.get(job_id).to_view()


@router.post("/{job_id}/cancel", response_model=JobView)
def cancel_job(job_id: str):
    manager = get_job_manager()
    manager.cancel(job_id)
    return manager.get(job_id).to_view()


@router.get("/{job_id}/download")
def download(job_id: str):
    job = get_job_manager().get(job_id)
    if not job.download_ready:
        raise InvalidJobStateError("the job artifact is not ready yet", status_code=409)
    filename = f"{job.template_id or 'webcoder'}-generated.zip"
    return FileResponse(str(job.artifact), media_type="application/zip", filename=filename)
