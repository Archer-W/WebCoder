"""Build the ``docker run`` wrapper around an agent's in-container argv, and write the
secret env-file.

Isolation: non-root user (baked in the image), all Linux capabilities dropped,
no-new-privileges, a pids cap, and memory/cpu limits — so untrusted generated code that
runs during a build is contained. The job workspace is the only writable mount; the
secret is passed via a mode-600 ``--env-file`` (unlinked right after launch) so it never
appears on ``ps`` or in ``docker inspect``.

Note: the rootfs is intentionally NOT ``--read-only`` — the CLIs need a writable HOME
for session state. Tighten later by mounting a tmpfs over HOME if required.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DockerConfig:
    image: str
    network: str = "bridge"
    mem: str = "2g"
    cpus: str = "2"
    pids: int = 512

    @classmethod
    def from_settings(cls, settings) -> "DockerConfig":
        return cls(
            image=settings.docker_image,
            network=settings.docker_network,
            mem=settings.job_mem,
            cpus=str(settings.job_cpus),
            pids=settings.job_pids,
        )


CONTAINER_WORKDIR = "/work"


def build_docker_argv(inner_argv: list[str], *, workspace: Path | str, config: DockerConfig,
                      name: str, env_file: str | None = None) -> list[str]:
    """Compose ``docker run ... <image> <inner_argv>``."""
    argv = [
        "docker", "run", "--rm", "--name", name,
        "-v", f"{Path(workspace).resolve()}:{CONTAINER_WORKDIR}:rw",
        "-w", CONTAINER_WORKDIR,
        "--network", config.network,
        "--memory", config.mem,
        "--cpus", str(config.cpus),
        "--pids-limit", str(config.pids),
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--tmpfs", "/tmp",
    ]
    if env_file:
        argv += ["--env-file", str(env_file)]
    argv.append(config.image)
    argv += inner_argv
    return argv


def write_env_file(env: dict[str, str]) -> str:
    """Write ``KEY=VALUE`` lines to a mode-600 temp file; return its path.

    The caller must unlink it after launching the container.
    """
    fd, path = tempfile.mkstemp(prefix="webcoder-env-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for k, v in env.items():
                # env-file values are literal to end-of-line; tokens contain no newlines.
                fh.write(f"{k}={v}\n")
    except Exception:
        os.unlink(path)
        raise
    return path
