"""JobManager — drives each generation job through the pipeline.

One ``asyncio.Task`` per job, gated by a concurrency semaphore. A phase never raises
out of the task: any failure becomes ``FAILED`` + ``job.error`` (RCA's "never 500"
ethos). The long-running agent passes run in a worker thread (``asyncio.to_thread``)
and stream their output to the job's ``EventBus`` for SSE.

Pipeline (P2/P3): ingest -> prepare -> [clarify?] -> build -> [review -> fix]* ->
[verify] -> package -> done. P2 wires ingest/prepare/clarify/build/package; the effort
ladder (review/fix/verify) and harness staging arrive in P3.
"""

from __future__ import annotations

import asyncio
import shutil
import time
import uuid
from pathlib import Path

from ..agents.base import AgentRequest, AgentResult, Mode, PassKind
from ..agents.changed_files import changed_files as compute_changed_files
from ..audit.base import AuditEvent
from ..errors import InvalidJobStateError, JobNotFoundError, WebCoderError
from ..harness.builder import stage_harness
from ..harness.effort import model_for, plan_for
from ..harness.instructions import reviewer_brief
from ..harness.models import EffortLevel
from ..harness.reviewers import consolidate, fan_out_reviews, is_blocker
from ..harness.verify import verify_workspace
from ..ingest.ingestor import build_requirements
from ..packaging.zipper import zip_workspace
from .events import EventBus
from .models import Job, JobStatus, Phase
from .workspace import append_clarifications, prepare_workspace


class JobManager:
    def __init__(self, settings, agent_provider, runner_provider, audit_logger):
        self._settings = settings
        self._get_agent = agent_provider
        self._get_runner = runner_provider
        self._audit = audit_logger
        self._jobs: dict[str, Job] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._sem: asyncio.Semaphore | None = None

    # -- public API ------------------------------------------------------------
    async def create(self, *, prompt: str, effort: EffortLevel, interactive: bool,
                     template_id: str | None = None, upload_name: str | None = None,
                     upload_data: bytes | None = None) -> Job:
        self._sweep()
        loop = asyncio.get_running_loop()
        job = Job(
            id=uuid.uuid4().hex,
            prompt=prompt,
            effort=effort,
            interactive=interactive,
            template_id=template_id,
            upload_name=upload_name,
            upload_data=upload_data,
        )
        job.bus = EventBus(loop)
        job.answer_event = asyncio.Event()
        self._jobs[job.id] = job
        self._tasks[job.id] = asyncio.create_task(self._run(job))
        return job

    def get(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise JobNotFoundError(f"job '{job_id}' not found")
        return job

    async def submit_answers(self, job_id: str, answers: dict[str, str]) -> None:
        job = self.get(job_id)
        if job.status != JobStatus.AWAITING_INPUT:
            raise InvalidJobStateError(f"job '{job_id}' is not awaiting input")
        job.answers.update(answers)
        if job.answer_event:
            job.answer_event.set()

    def cancel(self, job_id: str) -> None:
        self.get(job_id)  # existence check (raises 404)
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()

    # -- pipeline --------------------------------------------------------------
    async def _run(self, job: Job) -> None:
        t0 = time.time()
        try:
            async with self._semaphore():
                job.status = JobStatus.RUNNING
                job.effort_plan = plan_for(job.effort, self._settings.harness_dir)
                await self._ingest(job)
                await self._prepare(job)
                await self._clarify(job)
                await self._build(job)
                await self._review_and_fix(job)
                await self._verify(job)
                await self._package(job)
                self._set_phase(job, Phase.DONE, "Done.", 1.0)
                job.status = JobStatus.DONE
                self._publish_status(job)
        except asyncio.CancelledError:
            job.status = JobStatus.CANCELLED
            job.message = "Cancelled."
            self._publish_status(job)
            raise
        except WebCoderError as exc:
            job.status = JobStatus.FAILED
            job.error = str(exc)
            self._publish_status(job)
        except Exception as exc:  # noqa: BLE001 - never leak a raw crash; record it
            job.status = JobStatus.FAILED
            job.error = f"internal error: {exc}"
            self._publish_status(job)
        finally:
            job.touch()
            self._emit_audit(job, time.time() - t0)
            if job.bus:
                job.bus.close()

    async def _ingest(self, job: Job) -> None:
        self._set_phase(job, Phase.INGEST, "Reading requirements…", 0.05)
        job.requirements = await asyncio.to_thread(
            build_requirements, job.prompt, job.upload_name, job.upload_data
        )
        job.upload_data = None  # free the raw upload

    async def _prepare(self, job: Job) -> None:
        self._set_phase(job, Phase.PREPARE, "Preparing workspace…", 0.10)
        job.workspace = await asyncio.to_thread(
            prepare_workspace, job.id, job.template_id, job.requirements,
            self._settings.templates_dir, self._settings.jobs_dir,
        )
        # Stage the harness (instructions + superpowers/domain skills) for the agent.
        job.skills_dir = await asyncio.to_thread(
            stage_harness, job.workspace,
            prompt_summary=self._prompt_summary(job), plan=job.effort_plan,
            interactive=job.interactive, agent_key=self._settings.agent,
            harness_dir=self._settings.harness_dir,
        )

    async def _clarify(self, job: Job) -> None:
        # Hands-free never asks (req 5, structural).
        if not job.interactive:
            return
        self._set_phase(job, Phase.CLARIFY, "Checking for clarifications…", 0.15)
        result = await self._agent_pass(job, kind=PassKind.CLARIFY, mode=Mode.INTERACTIVE)
        if not result.questions:
            return
        job.questions = result.questions
        job.status = JobStatus.AWAITING_INPUT
        self._publish_status(job)
        # Wait for answers, but never park forever — proceed with assumptions on timeout.
        try:
            await asyncio.wait_for(job.answer_event.wait(), timeout=self._settings.clarify_wait_s)
        except asyncio.TimeoutError:
            self._publish(job, {"type": "log", "text": "No answer received in time; "
                                                        "proceeding with best assumptions."})
        job.answer_event.clear()
        if job.answers:
            await asyncio.to_thread(append_clarifications, job.workspace,
                                    dict(job.answers), job.questions)
        job.questions = []
        job.status = JobStatus.RUNNING
        self._publish_status(job)

    async def _build(self, job: Job) -> None:
        self._set_phase(job, Phase.BUILD, "Generating code…", 0.40)
        mode = Mode.INTERACTIVE if job.interactive else Mode.HANDS_FREE
        result = await self._agent_pass(job, kind=PassKind.BUILD, mode=mode)
        job.session_id = result.session_id
        if not result.exit_ok:
            raise WebCoderError("the build pass did not complete successfully")
        job.changed_files = result.changed_files or await asyncio.to_thread(
            compute_changed_files, job.workspace
        )

    async def _review_and_fix(self, job: Job) -> None:
        """Fan out independent reviewers (fresh sessions), then a consolidation fix.

        The number of reviewers scales with effort (req 4); each is a fresh, independent
        agent session over the committed diff. A final whole-repo review runs for high/max.
        """
        plan = job.effort_plan
        if not plan.reviewers:
            return
        self._set_phase(
            job, Phase.REVIEW,
            f"Running {len(plan.reviewers)} independent reviewer(s): {', '.join(plan.reviewers)}…",
            0.60,
        )

        async def run_review(persona: str) -> str:
            res = await self._agent_pass(
                job, kind=PassKind.REVIEW, mode=Mode.HANDS_FREE, independent=True,
                reviewer_persona=persona,
                extra_prompt=reviewer_brief(persona, job.changed_files),
            )
            return res.output

        findings = await fan_out_reviews(run_review, plan.reviewers)
        has_blocker = any(is_blocker(f) for f in findings)
        if plan.fix_rounds > 0 and findings:
            self._set_phase(job, Phase.FIX, "Applying review fixes…", 0.70)
            await self._fix(job, consolidate(findings))
            if has_blocker:
                self._publish(job, {"type": "log", "text": "Addressed blocking review findings."})

        if plan.final_review:
            self._set_phase(job, Phase.REVIEW, "Final whole-repo review…", 0.76)
            await self._agent_pass(
                job, kind=PassKind.REVIEW, mode=Mode.HANDS_FREE, independent=True,
                reviewer_persona="final",
                extra_prompt=reviewer_brief("final", job.changed_files),
            )

    async def _fix(self, job: Job, findings_text: str) -> None:
        result = await self._agent_pass(
            job, kind=PassKind.FIX, mode=Mode.HANDS_FREE, extra_prompt=findings_text
        )
        if not result.exit_ok:
            raise WebCoderError("the fix pass did not complete successfully")
        job.changed_files = result.changed_files or job.changed_files

    async def _verify(self, job: Job) -> None:
        if not job.effort_plan.verify:
            return
        self._set_phase(job, Phase.VERIFY, "Verifying generated repo…", 0.82)
        result = await asyncio.to_thread(verify_workspace, job.workspace)
        self._publish(job, {"type": "log", "text": result.summary})
        if result.passed:
            return
        # One bounded fix + re-verify (verification-before-completion, orchestrator-enforced).
        self._set_phase(job, Phase.FIX, "Fixing verification issues…", 0.85)
        await self._fix(job, "Verification failed. Fix these issues:\n" + result.summary)
        result2 = await asyncio.to_thread(verify_workspace, job.workspace)
        self._publish(job, {"type": "log", "text": result2.summary})
        if not result2.passed:
            raise WebCoderError(f"verification failed: {result2.summary}")

    async def _package(self, job: Job) -> None:
        self._set_phase(job, Phase.PACKAGE, "Packaging repository…", 0.90)
        out = Path(self._settings.jobs_dir) / job.id / "artifact.zip"
        root = f"{job.template_id or 'webcoder'}-generated"
        job.artifact = await asyncio.to_thread(zip_workspace, job.workspace, out, root)

    # -- agent invocation ------------------------------------------------------
    async def _agent_pass(self, job: Job, *, kind: PassKind, mode: Mode,
                          reviewer_persona: str | None = None,
                          extra_prompt: str | None = None,
                          independent: bool = False) -> AgentResult:
        agent = self._get_agent()
        runner = self._get_runner()

        def cb(ev) -> None:
            self._publish(job, {"type": "log", "event": ev.type, "text": ev.text, "tool": ev.tool})

        # Reviewers are independent: a fresh session, not threaded on the build session.
        session_id = None if independent else job.session_id
        req = AgentRequest(
            workspace=job.workspace,
            prompt=job.requirements,
            kind=kind,
            mode=mode,
            model=self._resolve_model(job),
            skills_dir=job.skills_dir,
            session_id=session_id,
            reviewer_persona=reviewer_persona,
            extra_prompt=extra_prompt,
            timeout_s=self._settings.phase_timeout_s,
        )
        return await asyncio.to_thread(agent.run, req, runner, cb)

    def _resolve_model(self, job: Job) -> str | None:
        # Explicit override wins; otherwise the effort tier picks the model for this agent.
        if self._settings.model:
            return self._settings.model
        tier = job.effort_plan.model_tier if job.effort_plan else "base"
        return model_for(tier, self._settings.agent) or None

    def _prompt_summary(self, job: Job, limit: int = 400) -> str:
        text = " ".join((job.prompt or "").split())
        return text[:limit]

    # -- helpers ---------------------------------------------------------------
    def _semaphore(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(self._settings.max_concurrent_jobs)
        return self._sem

    def _set_phase(self, job: Job, phase: Phase, message: str, progress: float) -> None:
        job.phase = phase
        job.message = message
        job.progress = progress
        job.touch()
        self._publish(job, {"type": "phase", "phase": phase.value, "message": message,
                            "progress": progress})

    def _publish(self, job: Job, event: dict) -> None:
        if job.bus:
            job.bus.publish(event)

    def _publish_status(self, job: Job) -> None:
        self._publish(job, {"type": "status", "status": job.status.value,
                            "phase": job.phase.value, "error": job.error,
                            "download_ready": job.download_ready})

    def _emit_audit(self, job: Job, duration_s: float) -> None:
        try:
            self._audit.emit(AuditEvent(
                job_id=job.id, agent=self._settings.agent, effort=job.effort.value,
                template_id=job.template_id, interactive=job.interactive,
                status=job.status.value, duration_ms=round(duration_s * 1000, 1),
            ))
        except Exception:  # noqa: BLE001 - auditing must never break a job
            pass

    def _sweep(self) -> None:
        cutoff = time.time() - self._settings.job_ttl_s
        stale = [jid for jid, job in self._jobs.items()
                 if job.is_terminal and job.updated < cutoff]
        for jid in stale:
            job = self._jobs.pop(jid, None)
            self._tasks.pop(jid, None)
            if job:
                shutil.rmtree(Path(self._settings.jobs_dir) / job.id, ignore_errors=True)
