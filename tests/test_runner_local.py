"""P1 — LocalJobRunner streams output, reports exit codes, and enforces timeouts."""

from __future__ import annotations

import sys

from webcoder.runner.base import RunSpec
from webcoder.runner.local_runner import LocalJobRunner


def test_streams_stdout_stderr_and_exit_code(tmp_path):
    lines: list[tuple[str, str]] = []
    runner = LocalJobRunner()
    spec = RunSpec(
        argv=[sys.executable, "-c",
              "import sys; print('hello'); print('oops', file=sys.stderr); sys.exit(3)"],
        cwd=tmp_path,
    )
    res = runner.run(spec, on_line=lambda stream, line: lines.append((stream, line)))
    assert res.exit_code == 3
    assert not res.timed_out
    assert not res.ok
    assert ("stdout", "hello") in lines
    assert ("stderr", "oops") in lines


def test_env_is_passed_through(tmp_path):
    out: list[str] = []
    runner = LocalJobRunner()
    spec = RunSpec(
        argv=[sys.executable, "-c", "import os; print(os.environ.get('WC_TEST_VAR', 'MISSING'))"],
        cwd=tmp_path,
        env={"WC_TEST_VAR": "present"},
    )
    res = runner.run(spec, on_line=lambda stream, line: out.append(line))
    assert res.ok
    assert "present" in out


def test_timeout_kills_process(tmp_path):
    runner = LocalJobRunner()
    spec = RunSpec(
        argv=[sys.executable, "-c", "import time; time.sleep(10)"],
        cwd=tmp_path,
        timeout_s=1,
    )
    res = runner.run(spec)
    assert res.timed_out
    assert not res.ok
