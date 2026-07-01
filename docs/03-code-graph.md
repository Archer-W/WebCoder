# 03 — Code graph

Derived from the actual source (AST import analysis). Use this to navigate. Paths are
under `backend/webcoder/` unless noted.

## Package dependency graph (who imports whom)

Arrows point to the imported module. Leaf modules (no internal imports) are the stable
base; `deps.py` and `jobs/manager.py` are the hubs that wire everything together.

```
main ──▶ api.routes_meta ─▶ deps, catalog, config, harness.models, auth.base, api.schemas
     └─▶ api.routes_jobs ─▶ deps, config, errors, harness.models, api.schemas
                                   │
deps ─────────────────────────────┼─▶ agents.registry ─▶ agents.base
     ├─▶ agents.simulated ─▶ agents.base, agents.changed_files, jobs.store
     ├─▶ agents.claude_code ─┐
     ├─▶ agents.copilot ─────┼▶ agents.base, agents.changed_files, agents.prompts,
     │                        │  agents.stream, errors, runner.base
     ├─▶ runner.local_runner ─▶ runner.base, runner.proc
     ├─▶ runner.docker_runner ▶ runner.base, runner.command, runner.proc
     ├─▶ audit.{noop,file} ─▶ audit.base
     ├─▶ auth.anonymous ─▶ auth.base
     └─▶ jobs.manager ──────▶ (the pipeline hub, see below)

jobs.manager ─▶ jobs.{models,events,workspace,store*}, ingest.ingestor, packaging.zipper,
                agents.base, agents.changed_files, audit.base, errors,
                harness.{builder,effort,instructions,reviewers,verify,models}
jobs.models  ─▶ agents.base, api.schemas, harness.{effort,models}, jobs.events
jobs.workspace ▶ agents.changed_files, catalog, errors

harness.builder ─▶ harness.{effort,instructions,skills_loader}
harness.instructions ─▶ harness.effort ─▶ harness.models
ingest.ingestor ─▶ ingest.{docx_reader,pdf_reader}, errors
extensions ─▶ auth.base
```

*`agents.simulated` imports `jobs.store` (the shared TTL `SessionStore`) — the only
agents→jobs edge; it's a leaf utility, so no cycle.

**No import cycles.** `jobs/models.py` uses `TYPE_CHECKING` for `harness.effort.EffortPlan`
and `jobs.events.EventBus` to keep runtime imports acyclic.

## File-by-file (grouped by package)

### Top level (`backend/webcoder/`)
| File | LOC | Responsibility | Public symbols |
|---|--:|---|---|
| `main.py` | 65 | FastAPI app factory: routers, CORS, handlers, static SPA mount | `create_app` |
| `config.py` | 87 | Pydantic-settings, all `WC_*` env vars | `Settings`, `get_settings` |
| `deps.py` | 89 | `lru_cache` singletons + agent/runner selection | `get_agent(_registry)`, `get_runner`, `get_job_manager`, `get_audit_logger`, `get_principal` |
| `errors.py` | 67 | Domain exceptions + FastAPI handlers | `WebCoderError`, `JobNotFoundError`, `InvalidJobStateError`, `IngestError`, `AgentError`, `register_exception_handlers` |
| `extensions.py` | 81 | Plugin API: register agents / auth; load `WC_PLUGINS` | `register_agent`, `registered_agents`, `set_auth_provider`, `load_plugins` |
| `catalog.py` | 63 | Discover uploaded templates in `WC_TEMPLATES_DIR` | `TemplateSummary`, `list_templates`, `template_path` |

### `api/` — HTTP surface (thin)
| File | LOC | Responsibility | Public |
|---|--:|---|---|
| `routes_jobs.py` | 107 | submit / status / SSE events / answers / cancel / download | 6 routes |
| `routes_meta.py` | 54 | `/meta`, `/_internal/whoami`, `/_internal/health` | `meta`, `whoami`, `health` |
| `schemas.py` | 70 | Response DTOs (no secrets/paths) | `MetaResponse`, `JobView`, `CreateJobResponse`, `ClarifyQuestionOut`, `AnswersBody`, … |

### `jobs/` — orchestration
| File | LOC | Responsibility | Public |
|---|--:|---|---|
| `manager.py` | 330 | **The pipeline hub.** One task/job; ingest→prepare→clarify→build→review→fix→verify→package; semaphore, timeouts, cancel, audit, TTL sweep | `JobManager` |
| `models.py` | 109 | `Job` record + `JobStatus`/`Phase` enums + `to_view()` projection | `Job`, `JobStatus`, `Phase` |
| `events.py` | 71 | Per-job ring buffer + thread-safe SSE fan-out | `EventBus` |
| `workspace.py` | 58 | Copy template, git baseline, write REQUIREMENTS.md, append answers | `prepare_workspace`, `append_clarifications` |
| `store.py` | 46 | In-memory TTL `SessionStore` (copied from RCALibrary) | `SessionStore` |

### `agents/` — the CodingAgent seam
| File | LOC | Responsibility | Public |
|---|--:|---|---|
| `base.py` | 106 | Interface + data types (Request/Result/Event, PassKind, Mode) | `CodingAgent`, `AgentRequest`, `AgentResult`, `AgentEvent`, `ClarifyQuestion`, `PassKind`, `Mode` |
| `registry.py` | 27 | key→agent registry | `AgentRegistry` |
| `simulated.py` | 178 | Offline deterministic agent (default) | `SimulatedAgent` |
| `claude_code.py` | 95 | Claude Code CLI adapter (dev) | `ClaudeCodeAgent` |
| `copilot.py` | 86 | GitHub Copilot CLI adapter (prod) | `CopilotAgent` |
| `prompts.py` | 38 | Per-pass prompt composition (shared by real adapters) | `compose_prompt` |
| `stream.py` | 145 | `stream-json` + plain-text parsers, secret masking, `@@CLARIFY@@` harvest | `ClaudeStreamParser`, `PlainStreamParser`, `mask_secrets` |
| `changed_files.py` | 78 | Git baseline + diff (authoritative changed-file list) | `init_baseline`, `changed_files`, `git_available` |

### `runner/` — the JobRunner seam
| File | LOC | Responsibility | Public |
|---|--:|---|---|
| `base.py` | 44 | Interface + `RunSpec`/`RunResult` | `JobRunner`, `RunSpec`, `RunResult` |
| `local_runner.py` | 17 | Host subprocess | `LocalJobRunner` |
| `docker_runner.py` | 46 | Per-job container; env-file secret; kill-on-timeout | `DockerJobRunner` |
| `command.py` | 81 | `docker run` argv builder + mode-600 env-file writer | `DockerConfig`, `build_docker_argv`, `write_env_file` |
| `proc.py` | 65 | Shared streaming subprocess + timeout | `run_process` |

### `harness/` — quality
| File | LOC | Responsibility | Public |
|---|--:|---|---|
| `effort.py` | 105 | Effort ladder (data) + YAML override + model tiers | `EffortPlan`, `plan_for`, `load_ladder`, `model_for` |
| `models.py` | 37 | `EffortLevel` enum + descriptions | `EffortLevel` |
| `reviewers.py` | 44 | Independent reviewer fan-out + consolidation | `fan_out_reviews` (async), `consolidate`, `is_blocker` |
| `verify.py` | 78 | No-sentinel + `compileall` gate | `verify_workspace`, `find_sentinels`, `VerifyResult` |
| `builder.py` | 28 | Stage instructions + skills into workspace | `stage_harness` |
| `instructions.py` | 87 | Compose `AGENTS.md` + reviewer briefs | `build_instructions`, `reviewer_brief` |
| `skills_loader.py` | 49 | Copy superpowers + domain skills into `.claude/skills` / `.github/skills` | `stage_skills` |
| `template_map.py` | 78 | Scan `<<WEBCODER:…>>` edit points + draft a template-map SKILL.md | `scan_placeholders`, `draft_template_map`, `Placeholder` |

### `ingest/`, `packaging/`, `auth/`, `audit/`
| File | LOC | Responsibility | Public |
|---|--:|---|---|
| `ingest/ingestor.py` | 47 | Merge prompt + doc → requirements md | `build_requirements`, `extract_text` |
| `ingest/docx_reader.py` | 34 | .docx → text (python-docx) | `extract_docx` |
| `ingest/pdf_reader.py` | 32 | .pdf → text (pypdf) | `extract_pdf` |
| `packaging/zipper.py` | 53 | Zip workspace, exclude cruft/scaffolding | `zip_workspace` |
| `auth/{base,anonymous}.py` | 39 | Principal + anonymous provider (seam) | `Principal`, `AuthProvider`, `AnonymousAuthProvider` |
| `audit/{base,noop,file}.py` | 59 | AuditEvent + noop/file loggers (seam) | `AuditEvent`, `AuditLogger`, `NoopAuditLogger`, `FileAuditLogger` |

### Frontend (`frontend/`) & infra
| File | LOC | Responsibility |
|---|--:|---|
| `js/app.js` | 45 | Bootstrap + hash router (new-job / job views) |
| `js/views/view-new-job.js` | 91 | Submit form (prompt/upload/template/effort/interactive) |
| `js/views/view-job.js` | 138 | Live SSE progress, phase stepper, clarify panel, download |
| `js/api/{client,endpoints}.js` | 55 | fetch wrapper (+ multipart), the only URL-aware module |
| `js/core/dom.js` | 40 | `el`/`clear`/`mount` helpers (copied from RCALibrary) |
| `css/{tokens,app}.css` | 148 | Dark theme tokens + styles |
| `docker/Dockerfile.agent` | 35 | Node-22 sandbox image (both CLIs, non-root, bypass config) |
| `harness/ladder.yaml` | 43 | Effort ladder override (matches code defaults) |
| `templates/python-starter/` | — | Example template with `<<WEBCODER:…>>` edit points |

## Extension points (where to plug in)

| To add… | Do this |
|---|---|
| A new coding agent | Subclass `CodingAgent`; register in `deps.get_agent_registry` (or via `extensions.register_agent` in a `WC_PLUGINS` module) |
| A new runner (e.g. k8s, remote) | Implement `JobRunner`; wire in `deps.get_runner` |
| A pipeline phase | Add a `_phase` method + `Phase` enum value; call it in `JobManager._run` |
| An effort level / retune | Edit `harness/ladder.yaml` (or `_DEFAULT_LADDER` in `effort.py`) |
| A new upload format | Add a reader in `ingest/` + dispatch in `ingest/ingestor.extract_text` |
| A verify check | Extend `harness/verify.verify_workspace` |
| Real auth / audit sink | Implement the `auth`/`audit` Protocol; register in `deps` |
