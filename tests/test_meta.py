"""P0 — the app boots and /api/meta advertises the effort ladder, templates, agent."""

from __future__ import annotations


def test_health_ok(client):
    r = client.get("/api/_internal/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["audit_mode"] == "noop"


def test_meta_shape(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    m = r.json()
    assert m["agent"] == "simulated"
    assert m["default_effort"] == "medium"
    assert m["interactive_supported"] is True
    keys = [e["key"] for e in m["effort_levels"]]
    assert keys == ["low", "medium", "high", "max"]
    assert m["templates"] == []  # empty temp templates dir


def test_meta_lists_uploaded_template(client, wc_env):
    # Drop a bare template dir (no manifest) -> shows up by folder name.
    (wc_env["templates"] / "ran-python-starter").mkdir()
    # With a manifest -> name/description honoured.
    t2 = wc_env["templates"] / "voc-trend"
    t2.mkdir()
    (t2 / "manifest.yaml").write_text(
        "name: VoC Trend Kit\ndescription: config scripts for VoC trend\ntags: [ran, python]\n",
        encoding="utf-8",
    )
    r = client.get("/api/meta")
    templates = {t["id"]: t for t in r.json()["templates"]}
    assert templates["ran-python-starter"]["name"] == "ran-python-starter"
    assert templates["voc-trend"]["name"] == "VoC Trend Kit"
    assert templates["voc-trend"]["tags"] == ["ran", "python"]


def test_whoami_guest(client):
    r = client.get("/api/_internal/whoami")
    assert r.status_code == 200
    assert r.json()["subject"] == "guest"
