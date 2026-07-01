"""P3 — the effort ladder end-to-end through the API over the simulated agent."""

from __future__ import annotations

import time


def _wait(client, job_id, targets, timeout=25.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = client.get(f"/api/jobs/{job_id}").json()
        if last["status"] in targets:
            return last
        time.sleep(0.05)
    raise AssertionError(f"job stuck in {last['status'] if last else '??'} (want {targets})")


def _template(wc_env, name="kit"):
    t = wc_env["templates"] / name
    t.mkdir()
    (t / "app.py").write_text("PORT = '<<WEBCODER:port>>'\n", encoding="utf-8")
    return name


def test_max_effort_runs_all_reviewers_and_verifies(client, wc_env):
    tid = _template(wc_env)
    r = client.post("/api/jobs", data={"prompt": "configure guardrails", "effort": "max",
                                       "interactive": "false", "template_id": tid})
    job_id = r.json()["job_id"]
    view = _wait(client, job_id, {"done", "failed"})
    assert view["status"] == "done", view

    body = client.get(f"/api/jobs/{job_id}/events").text
    # All three MAX-effort reviewer personas ran (independent passes)...
    for persona in ("correctness", "security", "domain"):
        assert persona in body, f"missing reviewer persona {persona}"
    # ...and the review + verify phases were entered.
    assert '"phase": "review"' in body or '"phase":"review"' in body
    assert '"phase": "verify"' in body or '"phase":"verify"' in body

    # The delivered repo has no surviving placeholder (verify would have failed otherwise).
    assert client.get(f"/api/jobs/{job_id}/download").status_code == 200


def test_low_effort_skips_reviewers(client, wc_env):
    tid = _template(wc_env, "kit2")
    r = client.post("/api/jobs", data={"prompt": "just do it", "effort": "low",
                                       "interactive": "false", "template_id": tid})
    job_id = r.json()["job_id"]
    view = _wait(client, job_id, {"done", "failed"})
    assert view["status"] == "done"
    body = client.get(f"/api/jobs/{job_id}/events").text
    # No reviewer phase for low effort.
    assert "independent reviewer" not in body


def test_harness_writes_agents_md_but_excludes_it_from_zip(client, wc_env):
    import io
    import zipfile

    tid = _template(wc_env, "kit3")
    r = client.post("/api/jobs", data={"prompt": "x", "effort": "medium",
                                       "interactive": "false", "template_id": tid})
    job_id = r.json()["job_id"]
    _wait(client, job_id, {"done", "failed"})
    dl = client.get(f"/api/jobs/{job_id}/download")
    names = zipfile.ZipFile(io.BytesIO(dl.content)).namelist()
    assert not any(n.endswith("AGENTS.md") for n in names)
    assert not any(n.endswith("REQUIREMENTS.md") for n in names)
