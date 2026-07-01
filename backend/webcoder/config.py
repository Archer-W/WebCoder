"""Application configuration (pydantic-settings).

All settings are read from the environment with the ``WC_`` prefix (or a ``.env``
file). Path defaults resolve relative to the repository root so the app runs out of
the box with the ``simulated`` agent — no secret, Docker, or network required.

Secrets (``WC_ANTHROPIC_API_KEY``, ``WC_COPILOT_GITHUB_TOKEN``) live here and here
only: they are injected into the per-job container by the runner and appear in NO
``/api/*`` response model. See ``agents/`` and ``runner/``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py -> webcoder -> backend -> <repo root>
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WC_", env_file=".env", extra="ignore")

    # -- coding agent -----------------------------------------------------------
    # Which CodingAgent adapter drives generation. "simulated" (default) is the
    # free/offline deterministic agent shipped here — no secret, Docker, or network.
    # "claude_code" = Claude Code CLI (dev); "copilot" = GitHub Copilot CLI (prod).
    # An unknown value degrades to "simulated" (never crashes). Swapping dev->prod is
    # this one env var + the matching secret.
    agent: str = "simulated"

    # -- locations (data, kept outside the code tree) ---------------------------
    templates_dir: Path = REPO_ROOT / "templates"  # uploaded Python template repos
    jobs_dir: Path = REPO_ROOT / "data" / "jobs"  # per-job workspaces + artifacts
    harness_dir: Path = REPO_ROOT / "harness"  # vendored superpowers + domain skills
    frontend_dir: Path = REPO_ROOT / "frontend"

    # Optional extra static dir served at /ext (use-case custom assets). Mirrors RCA.
    frontend_ext_dir: Path | None = None

    # -- job orchestration ------------------------------------------------------
    max_concurrent_jobs: int = 2  # container-holding jobs run under this semaphore
    job_ttl_s: int = 24 * 3600  # drop a finished/idle job (+ its workspace/zip) after this
    artifact_ttl_s: int = 24 * 3600  # ZIP retention (swept lazily, mirrors RCA _SessionStore)
    max_clarify_rounds: int = 6  # safety cap on interactive back-and-forth per job
    clarify_wait_s: int = 1800  # auto-proceed if an absent user never answers (no parked container)
    job_timeout_s: int = 3600  # whole-job wall-clock cap
    phase_timeout_s: int = 1800  # per-phase (build / review / fix) wall-clock cap
    default_effort: str = "medium"  # low | medium | high | max

    # -- execution / Docker -----------------------------------------------------
    # When true, non-simulated agents run inside a Docker container (recommended,
    # required in practice because the host Node is too old for the CLIs). When false,
    # a LocalJobRunner runs the agent argv on the host (used by offline tests with the
    # simulated agent, and for CLI debugging on a host that does have Node 22).
    use_docker: bool = True
    docker_image: str = "webcoder-agent:latest"
    docker_network: str = "bridge"  # real agents need egress to the model API
    job_mem: str = "2g"
    job_cpus: str = "2"
    job_pids: int = 512

    # -- secrets (backend-only; injected into the container, never surfaced) -----
    anthropic_api_key: str = ""  # WC_ANTHROPIC_API_KEY  (claude_code)
    copilot_github_token: str = ""  # WC_COPILOT_GITHUB_TOKEN (copilot; PAT w/ "Copilot Requests")

    # Model override per agent (empty -> the adapter's default tier).
    model: str = ""

    # -- plugins (mirror RCA): comma-separated importable module paths ----------
    plugins: str = ""

    # -- usage logging (placeholder seam) ---------------------------------------
    audit_mode: str = "noop"  # "noop" | "file"
    audit_file: Path = REPO_ROOT / "audit.jsonl"

    # -- server -----------------------------------------------------------------
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: str = "*"


@lru_cache
def get_settings() -> Settings:
    return Settings()
