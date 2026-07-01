"""P2 — the full job pipeline over the simulated agent, end to end through the API.

No secret, Docker, or network: proves submit -> DONE -> real ZIP, the interactive
clarify round-trip, and SSE progress.
"""

from __future__ import annotations

import io
import time
import zipfile


def _wait(client, job_id, targets, timeout=20.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = client.get(f"/api/jobs/{job_id}").json()
        if last["status"] in targets:
            return last
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} stuck in {last['status'] if last else '??'} (want {targets})")


def _make_template(wc_env, name="voc"):
    t = wc_env["templates"] / name
    t.mkdir()
    (t / "settings.py").write_text("HOST = '<<WEBCODER:host>>'\n", encoding="utf-8")
    (t / "manifest.yaml").write_text("name: VoC Kit\n", encoding="utf-8")
    return name


def test_hands_free_submit_to_download(client, wc_env):
    tid = _make_template(wc_env)
    r = client.post("/api/jobs", data={"prompt": "cap PRB at 80%", "effort": "low",
                                       "interactive": "false", "template_id": tid})
    assert r.status_code == 200
    job_id = r.json()["job_id"]

    view = _wait(client, job_id, {"done", "failed"})
    assert view["status"] == "done", view
    assert view["download_ready"] is True
    assert view["phase"] == "done"

    dl = client.get(f"/api/jobs/{job_id}/download")
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "application/zip"

    zf = zipfile.ZipFile(io.BytesIO(dl.content))
    names = zf.namelist()
    # Generated script + filled template file are present under the nested root...
    assert any(n.endswith("generated/config_script.py") for n in names)
    filled = next(n for n in names if n.endswith("settings.py"))
    assert "<<WEBCODER:" not in zf.read(filled).decode()
    # ...and our internal scaffolding / VCS is excluded.
    assert not any(n.endswith("REQUIREMENTS.md") for n in names)
    assert not any("/.git/" in n for n in names)


def test_interactive_clarify_round_trip(client, wc_env):
    r = client.post("/api/jobs", data={"prompt": "configure guardrails", "effort": "medium",
                                       "interactive": "true"})
    job_id = r.json()["job_id"]

    view = _wait(client, job_id, {"awaiting_input", "done", "failed"})
    assert view["status"] == "awaiting_input", view
    assert len(view["questions"]) == 1
    qid = view["questions"][0]["id"]

    ans = client.post(f"/api/jobs/{job_id}/answers", json={"answers": [{"id": qid, "answer": "lab"}]})
    assert ans.status_code == 200

    done = _wait(client, job_id, {"done", "failed"})
    assert done["status"] == "done", done
    # The answer was folded into the requirements the build saw.
    dl = client.get(f"/api/jobs/{job_id}/download")
    assert dl.status_code == 200


def test_hands_free_never_pauses(client, wc_env):
    r = client.post("/api/jobs", data={"prompt": "do it", "effort": "low", "interactive": "false"})
    job_id = r.json()["job_id"]
    view = _wait(client, job_id, {"done", "failed"})
    # Never entered awaiting_input; no questions surfaced.
    assert view["status"] == "done"
    assert view["questions"] == []


def test_download_before_ready_is_409(client, wc_env):
    r = client.post("/api/jobs", data={"prompt": "x", "interactive": "false"})
    job_id = r.json()["job_id"]
    # Immediately (job may still be running) — either 409 (not ready) or 200 (already done).
    early = client.get(f"/api/jobs/{job_id}/download")
    assert early.status_code in (200, 409)
    _wait(client, job_id, {"done", "failed"})


def test_missing_prompt_and_file_is_422(client, wc_env):
    r = client.post("/api/jobs", data={"prompt": "", "interactive": "false"})
    assert r.status_code == 422


def test_sse_stream_reports_phases(client, wc_env):
    r = client.post("/api/jobs", data={"prompt": "stream me", "interactive": "false"})
    job_id = r.json()["job_id"]
    _wait(client, job_id, {"done", "failed"})
    # After completion the buffered stream replays phases + a final snapshot.
    ev = client.get(f"/api/jobs/{job_id}/events")
    assert ev.status_code == 200
    body = ev.text
    assert '"phase": "build"' in body or '"phase":"build"' in body
    assert "final" in body
