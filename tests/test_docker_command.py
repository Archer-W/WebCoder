"""P5 — Docker run argv builder + secret env-file (offline; no Docker needed)."""

from __future__ import annotations

import os

from webcoder.runner.command import DockerConfig, build_docker_argv, write_env_file


def test_build_docker_argv_structure(tmp_path):
    inner = ["claude", "-p", "do it", "--dangerously-skip-permissions"]
    cfg = DockerConfig(image="webcoder-agent:latest", network="bridge", mem="2g", cpus="2", pids=512)
    argv = build_docker_argv(inner, workspace=tmp_path, config=cfg, name="webcoder-abc",
                             env_file="/tmp/secret.env")

    assert argv[:4] == ["docker", "run", "--rm", "--name"]
    assert "webcoder-abc" in argv
    assert f"{tmp_path.resolve()}:/work:rw" in argv
    assert argv[argv.index("-w") + 1] == "/work"
    assert "--cap-drop" in argv and argv[argv.index("--cap-drop") + 1] == "ALL"
    assert "no-new-privileges" in argv
    assert argv[argv.index("--pids-limit") + 1] == "512"
    assert argv[argv.index("--env-file") + 1] == "/tmp/secret.env"
    # image precedes the inner argv, which is appended verbatim at the end.
    assert argv.index("webcoder-agent:latest") < argv.index("claude")
    assert argv[-4:] == inner


def test_no_env_file_when_absent(tmp_path):
    cfg = DockerConfig(image="img")
    argv = build_docker_argv(["copilot", "-p", "x"], workspace=tmp_path, config=cfg, name="n")
    assert "--env-file" not in argv


def test_write_env_file_is_mode_600_and_correct(tmp_path):
    path = write_env_file({"ANTHROPIC_API_KEY": "sk-ant-1", "GH_TOKEN": "gh-2"})
    try:
        assert oct(os.stat(path).st_mode & 0o777) == "0o600"
        content = open(path, encoding="utf-8").read()
        assert "ANTHROPIC_API_KEY=sk-ant-1" in content
        assert "GH_TOKEN=gh-2" in content
    finally:
        os.unlink(path)


def test_config_from_settings():
    from types import SimpleNamespace
    s = SimpleNamespace(docker_image="img:1", docker_network="none", job_mem="4g",
                        job_cpus=4, job_pids=256)
    cfg = DockerConfig.from_settings(s)
    assert cfg.image == "img:1" and cfg.network == "none" and cfg.cpus == "4" and cfg.pids == 256
