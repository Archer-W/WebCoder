"""P6 hardening — configured secrets never appear in any API response (req 6).

Secrets live only in Settings and are injected into the container by the runner; no
``/api/*`` model carries them. We prove it by configuring canary secrets, running a full
job, and scanning every response the frontend can see.
"""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

ANTHROPIC_CANARY = "sk-ant-CANARY-LEAK-0001"
COPILOT_CANARY = "github_pat_CANARY_LEAK_0002"


def _client_with_secrets(wc_env):
    mp = wc_env["monkeypatch"]
    mp.setenv("WC_ANTHROPIC_API_KEY", ANTHROPIC_CANARY)
    mp.setenv("WC_COPILOT_GITHUB_TOKEN", COPILOT_CANARY)
    from webcoder import config, deps
    from webcoder.main import create_app

    config.get_settings.cache_clear()
    deps.get_agent_registry.cache_clear()
    deps.get_job_manager.cache_clear()
    # Sanity: the secrets ARE configured in settings…
    s = config.get_settings()
    assert s.anthropic_api_key == ANTHROPIC_CANARY
    assert s.copilot_github_token == COPILOT_CANARY
    return TestClient(create_app())


def _run_job(client):
    job_id = client.post("/api/jobs", data={"prompt": "x", "interactive": "false"}).json()["job_id"]
    deadline = time.time() + 20
    while time.time() < deadline:
        if client.get(f"/api/jobs/{job_id}").json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    return job_id


def test_no_secret_in_any_response(wc_env):
    with _client_with_secrets(wc_env) as client:
        job_id = _run_job(client)
        surfaces = [
            client.get("/api/meta").text,
            client.get(f"/api/jobs/{job_id}").text,
            client.get(f"/api/jobs/{job_id}/events").text,
            client.get("/api/_internal/health").text,
        ]
        blob = "\n".join(surfaces)
        assert ANTHROPIC_CANARY not in blob
        assert COPILOT_CANARY not in blob
        # meta advertises only the agent NAME, never a secret.
        assert client.get("/api/meta").json()["agent"] == "simulated"
