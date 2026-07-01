# 05 — API, configuration & testing reference

## HTTP API

Base path `/api`. Interactive docs at `/docs` (FastAPI). The frontend uses only these.

| Method | Path | Body / params | Returns |
|---|---|---|---|
| POST | `/api/jobs` | multipart: `prompt`, `effort`, `interactive` (bool), `template_id?`, `file?` (≤20 MB) | `{job_id}` |
| GET | `/api/jobs/{id}` | — | `JobView` |
| GET | `/api/jobs/{id}/events` | — | SSE stream (`text/event-stream`) |
| POST | `/api/jobs/{id}/answers` | `{answers:[{id,answer}]}` (only when `awaiting_input`, else 409) | `JobView` |
| POST | `/api/jobs/{id}/cancel` | — | `JobView` |
| GET | `/api/jobs/{id}/download` | — | ZIP (`application/zip`; 409 until `done`) |
| GET | `/api/meta` | — | `MetaResponse` (agent name, effort ladder, templates) |
| GET | `/api/_internal/whoami` | — | `Principal` (guest) |
| GET | `/api/_internal/health` | — | `{status, audit_mode}` |

### `JobView` (the only job shape the frontend sees — no secrets, no paths)
```
job_id, status (queued|running|awaiting_input|done|failed|cancelled),
phase (ingest|prepare|clarify|build|review|fix|verify|package|done),
effort, interactive, template_id, progress (0..1), message, error,
questions:[{id, question, options}], download_ready
```

### SSE event shapes (`data: <json>` frames)
- `{type:"phase", phase, message, progress, seq}`
- `{type:"log", event, text, tool, seq}` — `event` ∈ assistant|tool_use|result|question|error|log
- `{type:"status", status, phase, error, download_ready, seq}`
- `{type:"final", ...JobView}` — terminal snapshot; the stream then closes

The browser (`frontend/js/views/view-job.js`) refetches `GET /api/jobs/{id}` on each
`status`/`final` event for the authoritative view (questions, download_ready).

## Configuration (env vars, prefix `WC_`)

All optional; defaults run the offline simulated agent. See `.env.example`.

| Var | Default | Meaning |
|---|---|---|
| `WC_AGENT` | `simulated` | `simulated` \| `claude_code` \| `copilot` (unknown → simulated) |
| `WC_TEMPLATES_DIR` | `./templates` | uploaded Python template repos |
| `WC_JOBS_DIR` | `./data/jobs` | per-job workspaces + artifacts |
| `WC_HARNESS_DIR` | `./harness` | vendored superpowers + domain skills + `ladder.yaml` |
| `WC_FRONTEND_DIR` | `./frontend` | static SPA (skipped if absent) |
| `WC_MAX_CONCURRENT_JOBS` | `2` | concurrency semaphore |
| `WC_DEFAULT_EFFORT` | `medium` | low \| medium \| high \| max |
| `WC_MAX_CLARIFY_ROUNDS` | `6` | interactive back-and-forth cap |
| `WC_CLARIFY_WAIT_S` | `1800` | auto-proceed if the user never answers |
| `WC_JOB_TIMEOUT_S` / `WC_PHASE_TIMEOUT_S` | `3600` / `1800` | wall-clock caps |
| `WC_USE_DOCKER` | `true` | run real agents in a container (else `LocalJobRunner`) |
| `WC_DOCKER_IMAGE` | `webcoder-agent:latest` | sandbox image |
| `WC_DOCKER_NETWORK` | `bridge` | container network (real agents need egress) |
| `WC_JOB_MEM` / `WC_JOB_CPUS` / `WC_JOB_PIDS` | `2g` / `2` / `512` | container limits |
| `WC_ANTHROPIC_API_KEY` | `""` | **secret** (claude_code) — backend only |
| `WC_COPILOT_GITHUB_TOKEN` | `""` | **secret** (copilot; PAT w/ "Copilot Requests") — backend only |
| `WC_MODEL` | `""` | override the effort-tier model |
| `WC_PLUGINS` | `""` | comma-separated importable modules (register agents/auth) |
| `WC_AUDIT_MODE` / `WC_AUDIT_FILE` | `noop` / `./audit.jsonl` | usage logging seam |
| `WC_HOST` / `WC_PORT` / `WC_CORS_ORIGINS` | `0.0.0.0` / `8000` / `*` | server |

## Testing

```bash
pytest                 # 47 tests, all offline (WC_AGENT=simulated), no Docker/network/secret
pytest tests/test_jobs_pipeline.py -v
```

### Inventory (12 files, 47 tests)
| File | Tests | Covers |
|---|--:|---|
| `test_meta.py` | 4 | boot, `/api/meta`, template listing, whoami |
| `test_agents_simulated.py` | 4 | build fills placeholder, clarify once/hands-free, review→fix |
| `test_runner_local.py` | 3 | stream stdout/stderr, env passthrough, timeout kill |
| `test_ingest.py` | 5 | prompt/text/docx extraction, unsupported type, empty |
| `test_jobs_pipeline.py` | 6 | submit→download, interactive clarify round-trip, hands-free, SSE, 422/409 |
| `test_effort_and_verify.py` | 6 | ladder scaling, YAML override, model tiers, verify sentinel/syntax |
| `test_effort_pipeline.py` | 3 | max runs 3 reviewers + verify, low skips reviewers, AGENTS.md excluded from zip |
| `test_stream_parser.py` | 5 | stream-json parse, clarify harvest, error result, non-JSON, masking |
| `test_claude_adapter.py` | 3 | argv/secret/changed-files, clarify, error → not ok (fake runner) |
| `test_copilot_adapter.py` | 3 | argv/secret/changed-files, clarify, nonzero exit (fake runner) |
| `test_docker_command.py` | 4 | `docker run` argv structure, env-file 600, config-from-settings |
| `test_security_no_secret_leak.py` | 1 | configured secrets never appear in any API response |

### Conventions (`tests/conftest.py`)
- `wc_env` fixture: temp `WC_*` dirs, `WC_AGENT=simulated`, `WC_USE_DOCKER=false`, clears
  all `lru_cache`s + `extensions._reset()` before/after each test.
- `client` fixture: a FastAPI `TestClient` over a freshly-built app on the temp env.
- **No pytest-asyncio**: async code is driven via the sync `TestClient` or `asyncio.run`.
- Real CLIs are tested via a **FakeRunner** (feeds canned stream output, writes a file so
  the git differ runs) — no Node/Docker/network.

### Adding a test
- New pipeline behaviour → extend `test_jobs_pipeline.py` / `test_effort_pipeline.py`
  (drive it through the API over the simulated agent).
- New adapter parsing → `test_stream_parser.py` + a FakeRunner test like
  `test_claude_adapter.py`.
- Anything touching secrets → assert against `test_security_no_secret_leak.py`'s pattern.

## Manual end-to-end (live server)

```bash
./run.sh &
curl -s localhost:8000/api/meta
JOB=$(curl -s -X POST localhost:8000/api/jobs \
  -F 'prompt=Cap PRB at 80%' -F 'effort=high' -F 'interactive=false' \
  -F 'template_id=python-starter' | python -c 'import sys,json;print(json.load(sys.stdin)["job_id"])')
# poll GET /api/jobs/$JOB until status=done, then:
curl -s -o out.zip localhost:8000/api/jobs/$JOB/download
```
