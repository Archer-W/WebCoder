# 04 — Design roadmap & enhancement backlog

## Build history

Built offline-first in seven phases; each is independently testable and P0–P4 need no
secret/Docker/network.

| Phase | Delivered | Key files |
|---|---|---|
| **P0** | App skeleton + seams; `/api/meta` boots | `main`, `config`, `deps`, `errors`, `extensions`, `auth/`, `audit/` |
| **P1** | `CodingAgent` seam + `SimulatedAgent` + `LocalJobRunner` + git differ | `agents/`, `runner/{base,local_runner,proc}`, `jobs/store` |
| **P2** | Async job pipeline, SSE, ingest, zip, routes; interactive clarify | `jobs/`, `ingest/`, `packaging/`, `api/routes_jobs` |
| **P3** | Effort ladder + independent reviewer fan-out + verify + harness staging | `harness/` |
| **P4** | Vanilla-JS SPA (form, SSE progress, clarify, download) — verified live | `frontend/` |
| **P5** | Docker runner + `ClaudeCodeAgent` + stream parser | `runner/{docker_runner,command}`, `agents/{claude_code,stream}`, `docker/` |
| **P6** | `CopilotAgent` + secret-leak hardening; dev→prod one env var | `agents/copilot`, `tests/test_security_no_secret_leak` |

State: **47 offline tests pass**; verified live end-to-end over the simulated agent
(submit → all phases → clean ZIP; interactive clarify; no secret leak).

## Must verify before the first real (live-CLI) run

These are the only things standing between "works with simulated" and "works with a real
agent". None was executable on this host (Node 12; needs Node 22 via the image).

1. **Build the sandbox image**: `docker build -f docker/Dockerfile.agent -t webcoder-agent:latest .`
   Confirm the image name matches `WC_DOCKER_IMAGE`. Pin CLI versions in the Dockerfile.
2. **⚠ Verify CLI flags** (isolated in each adapter's `_flags()` for a one-line fix):
   - `agents/claude_code.py`: `--output-format stream-json`, `--verbose`,
     `--dangerously-skip-permissions`, `--model`, `--resume` — check `claude --help`.
   - `agents/copilot.py`: `--allow-all-tools`, `--no-ask-user`, `--model`,
     `-p` — check `copilot --help`. (`--yolo`/`--autopilot`/`--max-autopilot-continues`
     from research were **not** used; add if confirmed and beneficial.)
3. **Confirm the Claude `result` stream-json schema** (`is_error`, `subtype`, `session_id`,
   `result`) against the installed version; `ClaudeStreamParser` keys off these.
4. **Confirm Copilot output parseability** — `PlainStreamParser` treats stdout lines as
   output + harvests `@@CLARIFY@@`. If Copilot emits JSON, add a JSON mode.
5. **Auth**: `WC_ANTHROPIC_API_KEY` (dev) reaches the container; Copilot PAT has the
   **"Copilot Requests"** permission. On failure the adapter returns `exit_ok=False` +
   `warnings=["auth"/"exit_code=…"]` and never leaks the token.
6. **Egress**: real agents need `WC_DOCKER_NETWORK=bridge` (HTTPS to the model API);
   `none` will break them. The simulated agent needs no egress.

## Open design decisions (deferred, with a recommendation)

| # | Decision | Recommendation | Where |
|---|---|---|---|
| D1 | **Durable job store** (survives restart) | Keep in-memory now (mirrors RCALibrary); add a file/SQLite backend behind `jobs/store.py` when needed | `jobs/store.py`, `jobs/manager.py` |
| D2 | **Cancel kills the container** | `cancel()` currently `task.cancel()`s; the `to_thread`'d subprocess keeps running. Track container name per pass and `docker rm -f` on cancel | `jobs/manager.py::cancel`, `runner/docker_runner.py` |
| D3 | **Egress policy** | Start with open `bridge`; add an allowlist egress proxy for locked-down deployments | `runner/command.py`, config |
| D4 | **Read-only rootfs** | Currently NOT `--read-only` (CLIs need a writable HOME). Tighten by mounting a tmpfs over HOME if required | `runner/command.py` |
| D5 | **Reviewer cost at `max`** | N reviewers = N concurrent containers. Cap via an inner semaphore if resource-bound | `jobs/manager.py::_review_and_fix`, `harness/reviewers.py` |
| D6 | **Docker UID write-back** | Non-root uid 10001; ensure the mounted workspace is writable by that uid (chown or `--user $(id -u)`) | `docker/Dockerfile.agent`, `runner/command.py` |
| D7 | **Multi-round clarify** | Single up-front round now; loop up to `WC_MAX_CLARIFY_ROUNDS` if the agent asks again after answers | `jobs/manager.py::_clarify` |

## Enhancement backlog (prioritized)

Each ticket: **goal** · *where to edit* · **acceptance**.

### Track A — make real agents production-ready
1. **Live-run Claude Code end to end.** *Build image; `WC_AGENT=claude_code` + key; run a
   real prompt against `python-starter`.* **Accept:** ZIP has real (not stub) filled
   placeholders; verify passes; token absent from logs; container `--rm`'d.
2. **Live-run Copilot; confirm the one-env-var swap.** *`WC_AGENT=copilot` + PAT.*
   **Accept:** reproduces #1.
3. **Flag/schema hardening.** *Adapters' `_flags()` + `agents/stream.py`.* **Accept:** a
   `--help` smoke check in CI or a startup probe; graceful degradation on drift.
4. **Cancel kills the container (D2).** **Accept:** cancelling a running job removes its
   container within seconds.

### Track B — the domain harness (the deferred, high-value work)
5. **Author the real Python template** (user-provided) into `templates/<id>/` with a
   `manifest.yaml` (+ optional `verify:` command). **Accept:** shows in `/api/meta`; a job
   fills its placeholders.
6. **Author the per-template `template-map` SKILL.md.** *Use
   `harness/template_map.draft_template_map` to bootstrap from the uploaded template, then
   refine into `templates/<id>/.webcoder/skills/` or `harness/skills/`.* **Accept:** the
   map lists every edit point with a validation command; verify enforces it.
7. **Vendor superpowers** into `harness/superpowers/` (`git clone obra/superpowers`).
   **Accept:** `skills_loader.stage_skills` copies real skills into the workspace; a real
   agent invokes them.
8. **Author RAN domain skills** (NetSkills `SKILL.md` format) + index in
   `harness/skills/MANIFEST.md`.

### Track C — platform robustness
9. **Durable job store (D1)** — survive restart; resume/inspect finished jobs.
10. **Template verification uses the manifest `verify:` command** in-container (not just
    `compileall`). *`harness/verify.py` + `manifest.yaml`.*
11. **Real auth + audit** — implement providers, register in `deps`; per-user job listing.
12. **Job list / history UI** — the frontend currently deep-links one job; add a list view.
13. **Upload-a-template admin flow** — a UI/endpoint to drop a template zip into
    `WC_TEMPLATES_DIR` (today it's a filesystem drop).

### Track D — quality of the harness itself
14. **Richer reviewer briefs with the actual diff** embedded (today: changed-file list).
    *`harness/instructions.reviewer_brief` + pass a git diff.*
15. **Blocker-gated fix loop** — loop review→fix up to `fix_rounds` until no `BLOCKER:`
    remains (today: single review + single consolidation fix).
16. **Adversarial verify at `max`** — multiple skeptics per finding (superpowers pattern).

## Guardrails when enhancing

- Keep the **invariants** in [02-architecture.md](02-architecture.md#invariants) true; the
  secret-leak test must stay green.
- Keep the **simulated agent** exercising any new pipeline machinery so CI stays offline.
- Don't branch on agent/runner type outside the registries — add behaviour to the seam.
- Update `docs/` + `AGENTS.md` when you change a seam or an invariant.
