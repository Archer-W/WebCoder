# WebCoder

**Vibe-code network-configuration scripts.** A RAN engineer types a prompt (or uploads
a Word/PDF spec), an agentic coding CLI generates the code on top of a **template repo**
guided by a quality **harness**, and the engineer downloads the finished repo as a ZIP —
no coding, no CLI, and no permission prompts on their side.

WebCoder mirrors the sibling app **RCALibrary** (FastAPI backend + vanilla-JS SPA + a
pluggable engine seam) and is, in effect, RCALibrary's declared-but-unbuilt *"L3 CLI
super-agent that writes & runs scripts."*

## Quickstart (offline, no secret / Docker / network)

```bash
pip install -r requirements.txt
./run.sh                       # uvicorn on http://localhost:8000
```

Open <http://localhost:8000/>. The default agent is `simulated` (free, deterministic,
offline), so you can drive the whole flow — prompt → progress → download ZIP — with no
setup. Interactive API docs at `/docs`.

```bash
pytest                         # full suite runs against the simulated agent (no I/O)
```

## How it works

1. **Submit** (`POST /api/jobs`) — prompt, optional Word/PDF, effort, interactive flag,
   template. → `job_id`.
2. **Pipeline** (`jobs/manager.py`, one async task per job):
   `ingest → prepare → [clarify?] → build → review×N → fix → verify → package → done`.
3. **Watch** — `GET /api/jobs/{id}/events` streams phase/log/status over SSE.
4. **Clarify (optional)** — in interactive mode the agent asks *only if needed*; the job
   pauses `awaiting_input`, the GUI collects answers (`POST .../answers`), then proceeds.
5. **Download** — `GET /api/jobs/{id}/download` returns the generated repo as a ZIP.

The coding agent runs **headless in a per-job Docker sandbox** with all permissions
preconfigured — no prompt ever reaches the user (req 6). Secrets live only in the backend
and are injected into the container; they appear in no API response.

## Effort ladder (quality knob)

The user picks an effort; the backend runs that many **independent** reviewer passes
(fresh agent sessions over the committed diff) plus verification. Retune in
[`harness/ladder.yaml`](harness/ladder.yaml).

| effort | independent reviewers | fix rounds | final review | verify | model tier |
|---|---|---|---|---|---|
| low | 0 | 0 | no | no | base |
| medium | 2 (spec, quality) | 1 | no | yes | base |
| high | 2 (correctness, quality) | 2 | yes | yes | strong |
| max | 3 (correctness, security, domain) | 3 | yes | yes | strongest |

## Pluggable coding agent (dev → prod)

One adapter seam, selected by `WC_AGENT`:

| `WC_AGENT` | agent | secret | use |
|---|---|---|---|
| `simulated` | offline deterministic | none | default; tests; demos |
| `claude_code` | Claude Code CLI | `WC_ANTHROPIC_API_KEY` | development |
| `copilot` | GitHub Copilot CLI | `WC_COPILOT_GITHUB_TOKEN` (PAT w/ "Copilot Requests") | production |

Dev→prod is that one env var + the matching secret — same image, runner, pipeline, and
harness. Build the sandbox image once: see [`docker/README.md`](docker/README.md).

## Repository map

| Path | What it is |
|---|---|
| [`backend/webcoder/`](backend/webcoder/) | FastAPI app + the job pipeline |
| `backend/webcoder/agents/` | the `CodingAgent` seam: `simulated`, `claude_code`, `copilot` + stream parser |
| `backend/webcoder/runner/` | `JobRunner`: `LocalJobRunner`, `DockerJobRunner` + the `docker run` builder |
| `backend/webcoder/jobs/` | job model, TTL store, async manager, SSE event bus, workspace prep |
| `backend/webcoder/harness/` | effort ladder, reviewer fan-out, verify, skill/instruction staging, template-map |
| `backend/webcoder/ingest/` | Word/PDF/text → requirements spec |
| [`frontend/`](frontend/) | vanilla-JS SPA (form, SSE progress, clarify panel, download) |
| [`harness/`](harness/) | vendored superpowers + domain skills + `ladder.yaml` (data) |
| [`templates/`](templates/) | uploaded Python template repos (`python-starter` ships as an example) |
| [`docker/`](docker/) | the agent sandbox image |
| [`tests/`](tests/) | the offline suite (simulated agent — no secret/Docker/network) |

Start at [AGENTS.md](AGENTS.md).

## Docs (handoff / continuing the project)

Full documentation for picking up and enhancing WebCoder lives in [`docs/`](docs/):

- [00 — Handoff (start here)](docs/00-handoff.md)
- [01 — Requirements & features](docs/01-requirements-and-features.md)
- [02 — Architecture](docs/02-architecture.md)
- [03 — Code graph](docs/03-code-graph.md)
- [04 — Roadmap & backlog](docs/04-roadmap.md)
- [05 — API, config & testing](docs/05-api-config-testing.md)

## Configuration

All env vars are prefixed `WC_`; see [`.env.example`](.env.example). Nothing is required
to run the simulated agent.
