# AGENTS.md — read this first

Orients any AI agent (or developer) working on **WebCoder**. Read it before editing.

## What this repo is

WebCoder generates network-configuration script repos from a natural-language prompt (or
an uploaded Word/PDF spec). A pluggable coding CLI runs headless in a per-job Docker
sandbox, fills in an uploaded **template repo** guided by a quality **harness**, and the
result is delivered as a downloadable ZIP. It deliberately mirrors the sibling app
**RCALibrary** (`../RCALibrary`): FastAPI factory, `lru_cache` deps, a plugin
`extensions` loader, an offline-first `simulated` default, and a vanilla-JS SPA.

## The core seams (don't fork around them)

- **CodingAgent** (`agents/base.py` + `agents/registry.py`) — mirrors RCALibrary's
  `Solution`/`SolutionRegistry`. One `run(req, runner, stream_cb)` covers every pass
  (clarify/build/review/fix); the *kind* selects behaviour, so the effort ladder is
  **data**, not branches. Add an agent by registering it in `deps.get_agent_registry` (or
  via `extensions.register_agent` from a plugin). Never branch on agent type elsewhere.
- **JobRunner** (`runner/base.py`) — executes an agent's *path-free* argv. `LocalJobRunner`
  (host) and `DockerJobRunner` (sandbox) are interchangeable; adapters never import Docker.
- **SessionStore** (`jobs/store.py`) — the TTL store copied structurally from
  RCALibrary's `ai/engine.py`; prunes on touch (no cron).
- **EventBus** (`jobs/events.py`) — per-job ring buffer + SSE fan-out; `publish` is
  thread-safe (agent passes run in `asyncio.to_thread`).

## Invariants (keep these true)

1. **No secret ever reaches the frontend.** Secrets live only in `Settings`
   (`WC_ANTHROPIC_API_KEY`, `WC_COPILOT_GITHUB_TOKEN`), are injected into the container by
   the runner via a mode-600 `--env-file`, and appear in NO `/api/*` model. There is a
   test (`test_security_no_secret_leak.py`) — keep it green.
2. **No permission prompt reaches the user (req 6).** Defense-in-depth: adapter autonomy
   flags (isolated in each adapter's `_flags()`), image-baked bypass config, and **no TTY**.
3. **Hands-free never pauses (req 5).** The clarify pass only runs in interactive mode and
   only asks if genuinely needed (`@@CLARIFY@@` channel).
4. **Git is the source of truth for changed files** — never the model's self-report.
5. **A phase never raises out of the job task** — failures become `FAILED` + `job.error`.
6. **The offline `simulated` agent must keep the whole pipeline testable** with no secret,
   Docker, or network. It runs the SAME differ / event / effort machinery a real agent does.

## Effort ladder

`harness/effort.py` (defaults) + `harness/ladder.yaml` (overrides). "More reviewers =
higher effort" is literally the length of the `reviewers` list. Reviewers are
**independent** (fresh sessions over the diff); superpowers skills supply in-agent
discipline.

## Deferred (per the locked project decision)

- **The template** is a Python repo the **user uploads** into `WC_TEMPLATES_DIR`. We do not
  author RAN-specific templates.
- **Domain harness skills** (incl. the per-template `template-map` skill) are authored
  later against the uploaded code. `harness/template_map.py` ships the scan +
  draft-generator and a clean insertion point.
- **CLI flags** marked `⚠` in `agents/claude_code.py` / `agents/copilot.py` must be verified
  against `claude --help` / `copilot --help` for the installed versions.

## Run it

```bash
pip install -r requirements.txt
./run.sh            # http://localhost:8000  (WC_AGENT=simulated by default)
pytest              # offline suite
```

Switch to a real agent: build the image (`docker/README.md`), then
`WC_AGENT=claude_code WC_ANTHROPIC_API_KEY=… ./run.sh` (dev) or
`WC_AGENT=copilot WC_COPILOT_GITHUB_TOKEN=… ./run.sh` (prod).
