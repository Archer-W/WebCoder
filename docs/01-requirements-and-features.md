# 01 — Requirements & implemented features

## Original requirements (verbatim intent)

WebCoder is an app that lets RAN engineers vibe-code network-configuration scripts:

1. **UI with AI via a web GUI** — user types a prompt or uploads a Word/PDF document of
   the configuration rules to implement.
2. **Agentic coding CLI reads the requirements and generates a code repo**; the user
   downloads the repo as a ZIP from the GUI when done.
3. **Template-based generation** — a template repo of env libraries is the base; the
   agent adds script files and/or fills placeholder sections. A **harness (skills)**
   teaches the agent where/how to change the code.
4. **Quality harness** (obra/superpowers-style) with a user-selectable **effort** that
   scales harness complexity (e.g. more independent code reviewers).
5. **Interactive toggle** — the agent asks clarifying questions *only if needed*;
   otherwise the user is hands-free.
6. **No permission prompts to the front-end** — all permissions preconfigured in the
   backend; the front-end barely does anything.

## Locked decisions (from the product owner)

- **Template** = a **Python** repo the user **uploads** into `WC_TEMPLATES_DIR` later. We
  do not author RAN-specific templates now.
- **Domain harness skills** (incl. a per-template `template-map` skill) are authored later
  against the uploaded code.
- **Execution** = **Docker-per-job** (host Node is v12; the CLIs need Node 22).
- **Coding agent is pluggable**; use **Claude Code CLI for dev**, swap to **Copilot CLI**
  for prod. Ship an **offline simulated** agent as the free default.
- **Scope** = full build in one pass, sequenced offline-first.

## Requirement → implementation map

| # | Requirement | Where it lives | Status |
|---|---|---|---|
| 1 | Prompt + Word/PDF upload via web GUI | `frontend/js/views/view-new-job.js`; `ingest/` (docx/pdf/text → `REQUIREMENTS.md`); `POST /api/jobs` multipart | ✅ |
| 2 | Agent generates repo → download ZIP | `jobs/manager.py` pipeline; `packaging/zipper.py`; `GET /api/jobs/{id}/download` | ✅ |
| 3 | Template base + harness teaches edits | `jobs/workspace.py` (copies template, git baseline); `harness/builder.py` + `skills_loader.py` (stages skills + `AGENTS.md`); `<<WEBCODER:...>>` sentinel + `harness/template_map.py` | ✅ (template + domain skills uploaded/authored later) |
| 4 | Effort scales harness (more reviewers) | `harness/effort.py` + `harness/ladder.yaml`; `harness/reviewers.py` (independent fan-out); `jobs/manager.py::_review_and_fix` | ✅ |
| 5 | Interactive clarify only if needed; else hands-free | `jobs/manager.py::_clarify`; `@@CLARIFY@@` channel (`agents/prompts.py`, `agents/stream.py`); `POST /api/jobs/{id}/answers`; `frontend/js/views/view-job.js` clarify panel | ✅ |
| 6 | No permission prompts / secrets to frontend | adapter `_flags()` autonomy; image-baked bypass config (`docker/Dockerfile.agent`); no TTY; secrets only in `Settings` → `--env-file` (`runner/command.py`); test `tests/test_security_no_secret_leak.py` | ✅ |

## Implemented feature checklist

**Backend / pipeline**
- [x] FastAPI app factory, CORS, exception handlers, static SPA mount (`main.py`, `errors.py`)
- [x] Pydantic-settings config, all `WC_*` env vars (`config.py`)
- [x] `lru_cache` dependency layer (`deps.py`) + plugin loader (`extensions.py`)
- [x] Auth seam (anonymous) + audit seam (noop/file) — mirror RCALibrary
- [x] Async **JobManager**: one task/job, concurrency semaphore, TTL sweep, per-phase timeouts, cancel, "never 500" (`jobs/manager.py`)
- [x] In-memory TTL **SessionStore** (`jobs/store.py`, copied from RCALibrary)
- [x] Per-job **EventBus** + **SSE** streaming with replay + heartbeats (`jobs/events.py`, `routes_jobs.py`)
- [x] Document **ingestion**: `.docx`/`.pdf`/`.txt`/`.md` → requirements (`ingest/`)
- [x] Workspace prep: template copy + git baseline + `REQUIREMENTS.md` (`jobs/workspace.py`)
- [x] **Packaging**: zip workspace, excluding VCS/build/harness scaffolding (`packaging/zipper.py`)

**Agents & runners**
- [x] `CodingAgent` seam + registry (`agents/base.py`, `agents/registry.py`)
- [x] `SimulatedAgent` — offline default; fills placeholders, canned clarify, review/fix (`agents/simulated.py`)
- [x] `ClaudeCodeAgent` — stream-json parse, `@@CLARIFY@@`, resume, model tier (`agents/claude_code.py`, `agents/stream.py`)
- [x] `CopilotAgent` — plain-output parse, autonomy flags, dual token env (`agents/copilot.py`)
- [x] Git-based changed-file detection (`agents/changed_files.py`)
- [x] `JobRunner` seam: `LocalJobRunner` + `DockerJobRunner` + `docker run` builder + secret env-file (`runner/`)

**Harness (quality)**
- [x] Effort ladder low/medium/high/max, YAML-overridable (`harness/effort.py`, `harness/ladder.yaml`)
- [x] Independent reviewer fan-out (fresh sessions over the diff), consolidation fix (`harness/reviewers.py`)
- [x] Orchestrator-enforced verify: no surviving sentinel + `compileall` (`harness/verify.py`)
- [x] Instruction + skill staging into workspace per agent (`harness/builder.py`, `instructions.py`, `skills_loader.py`)
- [x] Template-map scan + draft generator (`harness/template_map.py`)

**Frontend**
- [x] Vanilla-JS SPA: new-job form, live SSE progress + phase stepper, clarify panel, download (`frontend/`)

**Ops / docs**
- [x] Agent sandbox `Dockerfile.agent` + build/run docs (`docker/`)
- [x] Example `python-starter` template (`templates/`)
- [x] `README.md`, `AGENTS.md`, `.env.example`, this `docs/` set

## Not yet done (see [04-roadmap.md](04-roadmap.md))

- Author the real Python template + its `template-map`/domain skills (deferred by design).
- Vendor superpowers into `harness/superpowers/`.
- Verify CLI flags against `claude --help` / `copilot --help`; run against a live agent.
- Durable job store (survives restart), cancel-kills-container, egress policy.
