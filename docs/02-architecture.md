# 02 — Architecture

## Layered view

```
                              ┌───────────────────────────────────────────────┐
  Browser (vanilla JS SPA)    │ frontend/  form · SSE progress · clarify · dl  │
                              └───────────────┬───────────────────────────────┘
                                              │  HTTP + SSE  (/api/*)
                              ┌───────────────▼───────────────────────────────┐
  API layer                   │ api/routes_jobs · routes_meta   (thin)         │
                              └───────────────┬───────────────────────────────┘
                                              │  Depends() singletons
                              ┌───────────────▼───────────────────────────────┐
  Dependency layer            │ deps.py  (lru_cache: agent registry, runner,   │
                              │           job manager, audit, principal)       │
                              └───────────────┬───────────────────────────────┘
                                              │
                              ┌───────────────▼───────────────────────────────┐
  Orchestration               │ jobs/  manager (pipeline) · store · events ·   │
                              │        workspace · models                      │
                              └───┬───────────────┬───────────────┬────────────┘
                                  │               │               │
                 ┌────────────────▼──┐   ┌────────▼───────┐   ┌───▼─────────────┐
  Domain services  │ harness/         │   │ agents/        │   │ ingest/ +       │
                   │ effort · reviewers│  │ CodingAgent    │   │ packaging/      │
                   │ verify · builder  │  │ seam + adapters│   └─────────────────┘
                   └───────────────────┘  └───────┬────────┘
                                                  │ argv + env
                                          ┌───────▼────────┐
  Execution           │ runner/  JobRunner seam: Local | Docker            │
                                          └───────┬────────┘
                                                  │ docker run (per job)
                                          ┌───────▼────────────────────────┐
  Sandbox              │ docker/  Node-22 image · CLI · workspace mount    │
                                          └────────────────────────────────┘
```

Cross-cutting seams (all mirror RCALibrary): `auth/` (Principal), `audit/`
(AuditEvent), `extensions.py` (plugins register agents / auth), `config.py` (`WC_*`).

## The two swappable seams

Both are modeled on RCALibrary's `Solution`/`SolutionRegistry` — the caller looks the
implementation up in a registry and calls the interface; it never branches on type.

### CodingAgent — *what* generates the code (`agents/base.py`)
```python
class CodingAgent(ABC):
    key: str
    def info(self) -> AgentInfo: ...
    def run(self, req: AgentRequest, runner, stream_cb) -> AgentResult: ...
```
- One `run` handles every pass. `req.kind` ∈ {clarify, build, review, fix}; `req.mode` ∈
  {hands_free, interactive}; `req.reviewer_persona` + `req.extra_prompt` shape reviews/fixes.
- `AgentResult{session_id, output, changed_files, questions, exit_ok, warnings}`.
- Implementations: `SimulatedAgent` (offline), `ClaudeCodeAgent`, `CopilotAgent`.
- Registered in `deps.get_agent_registry`; selected by `WC_AGENT`; unknown → `simulated`.

### JobRunner — *where* the agent argv runs (`runner/base.py`)
```python
class JobRunner(ABC):
    def run(self, spec: RunSpec, on_line) -> RunResult: ...
```
- Adapters build a **path-free** argv (`claude -p …`), the runner sets the working dir
  (host workspace for `LocalJobRunner`; `/work` mount for `DockerJobRunner`).
- `DockerJobRunner` wraps the argv with `docker run` (`runner/command.py`), injects the
  secret via a mode-600 `--env-file`, streams output, `docker kill`s on timeout.

## Request flow (submit → download)

```
POST /api/jobs (multipart)         routes_jobs.create_job
  └─ manager.create(...)           jobs/manager.py   → job_id, spawns asyncio.Task
        _run(job):  (async task, under a concurrency Semaphore)
        1 ingest    ingest/ingestor.build_requirements  → REQUIREMENTS.md text
        2 prepare   jobs/workspace.prepare_workspace     copy template + git baseline
                    harness/builder.stage_harness        write AGENTS.md + stage skills
        3 clarify?  (interactive only) agent CLARIFY pass → questions?
                     ├─ yes → status=AWAITING_INPUT ─ wait on asyncio.Event ─┐
                     │        POST /answers sets Event → append to REQUIREMENTS.md
                     └─ no  → proceed
        4 build     agent BUILD pass (hands-free) → changed_files (git)
        5 review×N  harness/reviewers.fan_out_reviews  N fresh independent sessions
          fix       agent FIX pass with consolidated findings
          final     whole-repo review (high/max)
        6 verify    harness/verify.verify_workspace  (no sentinel + compileall) → bounded fix loop
        7 package   packaging/zipper.zip_workspace  → artifact.zip
        → status=DONE
  every transition → jobs/events.EventBus.publish → SSE  GET /api/jobs/{id}/events
GET /api/jobs/{id}/download        FileResponse(artifact.zip)   (409 until DONE)
```

Long agent passes run in `asyncio.to_thread` (adapters are synchronous/subprocess); the
`EventBus.publish` is thread-safe (hops to the loop via `call_soon_threadsafe`).

## Effort ladder (`harness/effort.py`, overridable in `harness/ladder.yaml`)

The user's effort picks a row; the backend runs that many **independent** reviewer passes
(fresh agent sessions over the committed diff). "More reviewers = higher effort" is
literally `len(reviewers)`.

| effort | reviewers (personas) | fix rounds | final review | verify | model tier |
|---|---|---|---|---|---|
| low | — | 0 | no | no | base |
| medium | spec, quality | 1 | no | yes | base |
| high | correctness, quality | 2 | yes | yes | strong |
| max | correctness, security, domain | 3 | yes | yes | strongest |

Model tier → real model (`MODEL_TIERS` in `effort.py`): base=adapter default;
strong=`claude-sonnet-4-5`/`claude-sonnet-4.5`; strongest=`claude-opus-4-8`/`claude-opus-4.7`.

## Agent × secret × use matrix

| `WC_AGENT` | class | secret env | output parse | runs where |
|---|---|---|---|---|
| `simulated` | `SimulatedAgent` | none | n/a (direct file writes) | in-process |
| `claude_code` | `ClaudeCodeAgent` | `WC_ANTHROPIC_API_KEY` | `stream-json` (`ClaudeStreamParser`) | Docker (or Local) |
| `copilot` | `CopilotAgent` | `WC_COPILOT_GITHUB_TOKEN` (+`GH_TOKEN`) | plain lines (`PlainStreamParser`) | Docker (or Local) |

## Invariants

These are enforced and tested — keep them true (also in `../AGENTS.md`):

1. **No secret reaches the frontend.** Secrets live only in `Settings`, injected into the
   container by the runner via a mode-600 `--env-file`, in **no** `/api/*` model.
   Guarded by `tests/test_security_no_secret_leak.py`.
2. **No permission prompt reaches the user (req 6).** Defense-in-depth: adapter autonomy
   flag (`_flags()`), image-baked bypass config, **no TTY** (piped I/O).
3. **Hands-free never pauses (req 5).** The clarify pass runs only in interactive mode and
   asks only if genuinely needed (`@@CLARIFY@@`).
4. **Git is the source of truth for changed files** — never the model's self-report.
5. **A phase never raises out of the job task** — failures become `FAILED` + `job.error`.
6. **The offline `simulated` agent keeps the whole pipeline testable** with no secret,
   Docker, or network — it runs the same differ/event/effort machinery a real agent does.
