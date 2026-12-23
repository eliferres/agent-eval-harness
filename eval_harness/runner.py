"""Running one folder of tests against one arm, in a throwaway copy and a process of its own."""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import IO

from .discovery import discovered
from .files import META, fingerprints, make_way, stage
from .records import Result, now

TEST_TIMEOUT = 300  # seconds for one run; without a limit, an arm that hangs holds a CI job open

LOG_LINES = 25  # kept from the end of a run's output: the last failure and the summary
LOG_BYTES = 1024 * 1024  # read back from each stream, however much an arm printed

# Not handed on. The first two name the folder the harness was started in, from where an arm could
# find the hidden tests. The third one takes every bare assert out of the tests.
WITHHELD = ("PWD", "OLDPWD", "PYTHONOPTIMIZE")

# The same log from every Python: no caret rows in a traceback, no colour codes.
PLAIN_LOG = {"PYTHONNODEBUGRANGES": "1", "PYTHON_COLORS": "0"}


def _command(staged: Path, report: Path, tests: list[str]) -> list[str]:
    child = Path(__file__).with_name("child.py").read_text(encoding="utf-8")
    return [sys.executable, "-c", child, str(staged), str(report), *tests]


def _kill(process: subprocess.Popen[bytes]) -> None:
    """End the child and what it started, so that a run does not wait for it or meet the next.

    A process that the arm moved to a session or a process group of its own is out of reach and
    goes on.
    """
    process.kill()
    # Windows has no process groups. Elsewhere, the errors mean that all of the group has ended.
    with contextlib.suppress(AttributeError, ProcessLookupError, PermissionError):
        os.killpg(process.pid, signal.SIGKILL)


def _wait(process: subprocess.Popen[bytes], timeout: float) -> int | None:
    """Return the child's exit status, or None when it did not end in time."""
    try:
        return process.wait(timeout)
    except subprocess.TimeoutExpired:
        return None
    finally:
        _kill(process)


def _end_of(stream: IO[bytes]) -> str:
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - LOG_BYTES))
    return stream.read().decode("utf-8", errors="replace").strip()


def _run(command: list[str], cwd: Path, timeout: float) -> tuple[int | None, str]:
    """Run a command and return its exit status, None when it was killed, and the end of its log.

    It writes to files, not pipes: a pipe stays open for as long as anything the arm started still
    holds it, and the harness would wait for that instead of for the tests.
    """
    environment = {name: os.environ[name] for name in os.environ if name not in WITHHELD}
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        with subprocess.Popen(
            command,
            cwd=cwd,
            env={**environment, **PLAIN_LOG},
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            start_new_session=True,
        ) as process:
            status = _wait(process, timeout)
        lines = "\n".join(filter(None, (_end_of(out), _end_of(err)))).splitlines()
    return status, "\n".join(lines[-LOG_LINES:])


def _read(report: Path) -> tuple[int, bool]:
    """Read how many tests ran and whether they passed; a run that was cut short left no report.

    The log would not do: an arm can print "Ran 5 tests". Nor would the exit status: an arm can end
    the process as a success after its tests have failed.
    """
    text = report.read_text(encoding="utf-8") if report.exists() else ""
    ran, _, outcome = text.partition(" ")
    return (int(ran), outcome == "passed") if ran.isdecimal() else (0, False)


def run_tests(arm_dir: Path, tests_dir: Path, timeout: float = TEST_TIMEOUT) -> Result:
    """Run a folder of tests against an arm and return what happened.

    Both are copied into a throwaway folder, where the tests win a clash of names. The arm never
    gains a copy of the tests, and nothing is copied back. The run starts in an empty folder, which
    is the arm's to fill: the report is written somewhere else.
    """
    rests_on = fingerprints(arm_dir, tests_dir)
    with tempfile.TemporaryDirectory() as staged, tempfile.TemporaryDirectory() as beside:
        stage(arm_dir, Path(staged), skip_meta=False)
        # The arm's own metadata goes; a data file of that name in a subfolder is part of its work.
        Path(staged, META).unlink(missing_ok=True)
        make_way(Path(staged), tests_dir)
        stage(tests_dir, Path(staged), skip_meta=False)
        scratch, report = Path(beside, "scratch"), Path(beside, "report")
        scratch.mkdir()
        command = _command(Path(staged), report, discovered(tests_dir))
        status, log = _run(command, scratch, timeout)
        ran, passed = _read(report)
    if status is None:
        log = f"the test run was killed after {timeout} seconds without finishing"
        return {"ok": False, "ran": 0, "timed_out": True, "output": log, "at": now(), **rests_on}
    ok = status == 0 and passed and ran > 0
    return {"ok": ok, "ran": ran, "output": log, "at": now(), **rests_on}
