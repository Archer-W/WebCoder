# 00 — Handoff: start here

You are picking up **WebCoder**, a working application. This doc gets you productive in
five minutes; the rest of `docs/` is the detail.

> Path convention in these docs: paths are relative to the WebCoder repo root
> (e.g. `backend/webcoder/jobs/manager.py`).

## What it is (one paragraph)

WebCoder lets a RAN engineer generate a network-configuration **script repo** from a
natural-language prompt or an uploaded Word/PDF spec. A pluggable coding CLI runs
**headless in a per-job Docker sandbox**, fills an uploaded **template repo** guided by a
quality **harness** whose depth scales with a user-picked **effort** level, and the
result is delivered as a downloadable **ZIP**. No coding, no CLI, and no permission
prompts reach the user. It mirrors the sibling app `../RCALibrary` (FastAPI + vanilla-JS
+ a pluggable engine seam) and realizes RCALibrary's declared-but-unbuilt "L3 CLI
super-agent."

## Current state (as of this handoff)

- **Complete and working** end-to-end over the offline `simulated` agent. Built in 7
  phases P0–P6 (see [04-roadmap.md](04-roadmap.md#build-history)).
- **47 offline tests pass** (`pytest`), no secret/Docker/network needed.
- **Real agents wired but not run here**: `claude_code` (dev) and `copilot` (prod)
  adapters exist and are unit-tested via a fake runner, but were **not executed against a
  live CLI** (this host has Node 12; the CLIs need Node 22 → the Docker image). See the
  ⚠ items in [04-roadmap.md](04-roadmap.md#must-verify-before-first-real-run).

## Run it

```bash
cd WebCoder
pip install -r requirements.txt      # fastapi, uvicorn, pydantic, pyyaml, python-docx, pypdf, pytest, httpx
./run.sh                             # http://localhost:8000  (WC_AGENT=simulated by default)
pytest                               # full offline suite (47 tests)
```

Drive it: open `/`, enter a prompt (or upload `.docx`/`.pdf`), pick the `python-starter`
template + an effort, click **Generate repository**, watch the live SSE pipeline, download
the ZIP. Tick the interactive box to see the clarify pause/answer flow.

Real agent (needs the image built — `docker/README.md`):
```bash
WC_AGENT=claude_code WC_ANTHROPIC_API_KEY=sk-ant-...  ./run.sh     # dev
WC_AGENT=copilot     WC_COPILOT_GITHUB_TOKEN=github_pat_...  ./run.sh  # prod (PAT needs "Copilot Requests")
```

## Where to look

| You want to… | Go to |
|---|---|
| Understand the requirements + what's implemented | [01-requirements-and-features.md](01-requirements-and-features.md) |
| Understand the architecture + request flow + invariants | [02-architecture.md](02-architecture.md) |
| Navigate the code (dependency graph, file-by-file) | [03-code-graph.md](03-code-graph.md) |
| Know what to build next + open decisions | [04-roadmap.md](04-roadmap.md) |
| Look up an endpoint, env var, or how to test | [05-api-config-testing.md](05-api-config-testing.md) |
| The two invariants you must not break | [02-architecture.md](02-architecture.md#invariants) + `../AGENTS.md` |

## The one mental model to keep

Everything hangs off two swappable **seams**, both modeled on RCALibrary's
`Solution`/`SolutionRegistry`:

- **`CodingAgent`** (`agents/`) — *what* runs the generation. `simulated` | `claude_code`
  | `copilot`, selected by `WC_AGENT`. One `run(req, runner, stream_cb)` covers every pass
  (clarify/build/review/fix); the *pass kind* selects behaviour.
- **`JobRunner`** (`runner/`) — *where* the agent argv executes. `LocalJobRunner` (host)
  or `DockerJobRunner` (sandbox). Adapters never import Docker.

The `JobManager` (`jobs/manager.py`) sequences passes through the pipeline; the effort
ladder (`harness/`) is **data** that decides how many independent reviewers run. Add a new
agent or runner without touching the pipeline. That's the whole design.
