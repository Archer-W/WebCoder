"""Shared subprocess plumbing for the runners.

Streams stdout/stderr line-by-line on separate threads (so a chatty process can't
deadlock on a full pipe) and enforces a timeout. ``on_timeout`` fires just before the
process is killed — the Docker runner uses it to ``docker kill`` the container.
"""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from typing import Callable, Mapping

from .base import LineCb, RunResult


def run_process(argv: list[str], *, cwd: Path | str | None = None,
                env: Mapping[str, str] | None = None, timeout_s: int | None = None,
                on_line: LineCb | None = None,
                on_timeout: Callable[[], None] | None = None) -> RunResult:
    full_env = {**os.environ, **{k: str(v) for k, v in (env or {}).items()}}
    proc = subprocess.Popen(
        argv,
        cwd=str(cwd) if cwd else None,
        env=full_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    def pump(stream, name: str) -> None:
        try:
            for line in stream:
                if on_line:
                    on_line(name, line.rstrip("\n"))
        finally:
            stream.close()

    threads = [
        threading.Thread(target=pump, args=(proc.stdout, "stdout"), daemon=True),
        threading.Thread(target=pump, args=(proc.stderr, "stderr"), daemon=True),
    ]
    for t in threads:
        t.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        if on_timeout:
            try:
                on_timeout()
            except Exception:  # noqa: BLE001
                pass
        proc.kill()
        proc.wait()
    for t in threads:
        t.join(timeout=1.0)

    code = proc.returncode if proc.returncode is not None else -1
    return RunResult(exit_code=code, timed_out=timed_out)
