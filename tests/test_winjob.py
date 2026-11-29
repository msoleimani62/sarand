"""Windows Job Objects for the command runner (SAR-04).

The Windows-only tests run in the Windows CI job; on other systems the module is
a set of no-ops and only that is checked.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest
from sarand.utils import winjob
from sarand.utils.command import run_cmd

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Objects")

_SPAWN_ORPHAN = (
    "import subprocess, sys\n"
    "child = subprocess.Popen(\n"
    "    [sys.executable, '-c', 'import time; time.sleep(120)'],\n"
    "    stdout=sys.stdout, stderr=sys.stderr,\n"
    ")\n"
    "open(sys.argv[1], 'w').write(str(child.pid))\n"
)

_SPAWN_TREE = _SPAWN_ORPHAN + "import time\ntime.sleep(120)\n"


def _alive(pid: int) -> bool:
    result = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
        capture_output=True,
        text=True,
        check=False,
    )
    return str(pid) in result.stdout


def _wait_gone(pid: int, seconds: float = 10.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.2)
    return False


def _read_pid(path: Path) -> int:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if path.exists() and path.read_text(encoding="utf-8").strip():
            return int(path.read_text(encoding="utf-8").strip())
        time.sleep(0.1)
    raise AssertionError("the child pid was never written")


@pytest.mark.skipif(sys.platform == "win32", reason="the no-op path")
def test_the_job_functions_are_no_ops_off_windows() -> None:
    assert winjob.attach(1) is False
    assert winjob.terminate(1) is False
    winjob.release(1)


@windows_only
def test_an_orphaned_grandchild_is_ended_when_the_command_times_out(
    tmp_path: Path,
) -> None:
    script = tmp_path / "orphan.py"
    pid_file = tmp_path / "pid.txt"
    script.write_text(_SPAWN_ORPHAN, encoding="utf-8")
    code, _, _ = run_cmd(
        [sys.executable, str(script), str(pid_file)], tmp_path, timeout=3
    )
    child = _read_pid(pid_file)
    try:
        assert code == 124
        assert _wait_gone(child)
    finally:
        subprocess.run(
            ["taskkill", "/PID", str(child), "/F"], capture_output=True, check=False
        )


@windows_only
def test_a_process_tree_is_ended_when_the_command_times_out(tmp_path: Path) -> None:
    script = tmp_path / "tree.py"
    pid_file = tmp_path / "pid.txt"
    script.write_text(_SPAWN_TREE, encoding="utf-8")
    code, _, _ = run_cmd(
        [sys.executable, str(script), str(pid_file)], tmp_path, timeout=3
    )
    child = _read_pid(pid_file)
    try:
        assert code == 124
        assert _wait_gone(child)
    finally:
        subprocess.run(
            ["taskkill", "/PID", str(child), "/F"], capture_output=True, check=False
        )


@windows_only
def test_a_command_that_ends_normally_does_not_lose_its_exit_code(
    tmp_path: Path,
) -> None:
    code, output, _ = run_cmd(
        [sys.executable, "-c", "import sys; print('ok'); sys.exit(3)"],
        tmp_path,
        timeout=30,
    )
    assert code == 3
    assert "ok" in output
    assert winjob._JOBS == {}
