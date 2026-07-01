# WebCoder agent sandbox

`Dockerfile.agent` builds the single image that runs the coding CLIs headless, one
container per job. It carries Node 22 (the host's Node 12 is too old), Python + git,
both CLIs, a non-root user, and baked permission-bypass config.

## Build

```bash
docker build -f docker/Dockerfile.agent -t webcoder-agent:latest .
```

## How it's used

`runner/docker_runner.py` runs, per agent pass:

```
docker run --rm --name webcoder-<rand> \
  -v <job-workspace>:/work:rw -w /work \
  --network bridge --memory 2g --cpus 2 --pids-limit 512 \
  --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp \
  --env-file <mode-600 secret file> \
  webcoder-agent:latest  claude -p "…" --output-format stream-json --dangerously-skip-permissions …
```

- The secret (`ANTHROPIC_API_KEY` for dev, `COPILOT_GITHUB_TOKEN` for prod) is injected
  only via the env-file, which is unlinked right after launch — never in `ps`/`docker inspect`.
- No TTY is allocated, so a stray permission prompt can never block.
- The workspace already contains the staged harness (`.claude/skills`, `AGENTS.md`), so
  the CLI discovers skills + instructions at `/work`.

## Switch dev → prod

Set `WC_AGENT=copilot` and `WC_COPILOT_GITHUB_TOKEN=github_pat_…` (a fine-grained PAT
with the **Copilot Requests** permission). Same image, runner, and pipeline.

> ⚠ Verify CLI flags against `claude --help` / `copilot --help` for the installed
> versions — they are isolated in each adapter's `_flags()` for a one-line fix.
