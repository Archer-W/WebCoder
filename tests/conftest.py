"""Shared test fixtures.

Every test runs against an isolated temp ``WC_*`` environment so nothing touches the
real templates/jobs dirs, and ``get_settings`` is re-read per test (its ``lru_cache``
is cleared). The default agent stays ``simulated`` so the whole suite needs no secret,
Docker, or network.
"""

from __future__ import annotations

import importlib
import os

import pytest


@pytest.fixture
def wc_env(tmp_path, monkeypatch):
    """Point WebCoder at temp dirs and reset cached settings + registered extensions."""
    templates = tmp_path / "templates"
    jobs = tmp_path / "jobs"
    harness = tmp_path / "harness"
    for d in (templates, jobs, harness):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("WC_AGENT", "simulated")
    monkeypatch.setenv("WC_TEMPLATES_DIR", str(templates))
    monkeypatch.setenv("WC_JOBS_DIR", str(jobs))
    monkeypatch.setenv("WC_HARNESS_DIR", str(harness))
    monkeypatch.setenv("WC_USE_DOCKER", "false")
    # No frontend dir in tests -> the static mount is skipped.
    monkeypatch.setenv("WC_FRONTEND_DIR", str(tmp_path / "no-frontend"))

    from webcoder import config, deps, extensions

    def _reset_caches():
        config.get_settings.cache_clear()
        deps.get_audit_logger.cache_clear()
        deps.get_agent_registry.cache_clear()
        deps.get_job_manager.cache_clear()
        extensions._reset()

    _reset_caches()

    yield {
        "templates": templates,
        "jobs": jobs,
        "harness": harness,
        "tmp_path": tmp_path,
        "monkeypatch": monkeypatch,
    }

    _reset_caches()


@pytest.fixture
def client(wc_env):
    """A FastAPI TestClient over a freshly-built app bound to the temp env."""
    from fastapi.testclient import TestClient

    from webcoder.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
