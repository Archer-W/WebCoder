"""DockerJobRunner — execute an agent argv inside a per-job sandbox container.

Wraps the adapter's path-free argv with ``docker run`` (see ``command.py``), mounts the
job workspace at ``/work``, injects the secret via a mode-600 ``--env-file`` (unlinked
immediately after launch), streams output back, and ``docker kill``s the container on
timeout. No TTY is allocated (piped I/O), so a stray permission prompt has nothing to
read and can never block (req 6).
"""

from __future__ import annotations

import os
import subprocess
import uuid

from .base import JobRunner, LineCb, RunResult, RunSpec
from .command import DockerConfig, build_docker_argv, write_env_file
from .proc import run_process


class DockerJobRunner(JobRunner):
    def __init__(self, settings):
        self._config = DockerConfig.from_settings(settings)

    def run(self, spec: RunSpec, on_line: LineCb | None = None) -> RunResult:
        name = f"webcoder-{uuid.uuid4().hex[:12]}"
        env_file: str | None = None
        try:
            if spec.env:
                env_file = write_env_file(dict(spec.env))
            argv = build_docker_argv(
                spec.argv, workspace=spec.cwd, config=self._config, name=name, env_file=env_file
            )

            def _kill() -> None:
                subprocess.run(["docker", "kill", name], capture_output=True)

            # The secret is in the env-file, not the docker client's process env.
            return run_process(argv, cwd=None, env={}, timeout_s=spec.timeout_s,
                               on_line=on_line, on_timeout=_kill)
        finally:
            if env_file:
                try:
                    os.unlink(env_file)
                except OSError:
                    pass
