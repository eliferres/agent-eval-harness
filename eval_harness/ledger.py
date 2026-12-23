"""The ledger of one task: runs/<task>/ledger.json, changed by one command at a time."""

from __future__ import annotations

import contextlib
import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import cast

from .files import fingerprints, iter_files, read_json
from .records import Arm, Ledger, LegName, Result, check_shape
from .tasks import HIDDEN, VISIBLE

LOCK_WAIT = 10.0  # seconds; only pack holds a ledger for longer than a few milliseconds

# The test folder each leg reads. The blindness check compares the arm with the hidden tests, so it
# rests on them as much as the hidden run does.
LEG_TESTS: dict[LegName, str] = {"visible": VISIBLE, "blindness": HIDDEN, "hidden": HIDDEN}


def ledger_path(runs_dir: Path, task_name: str) -> Path:
    """Return where a task's ledger is kept."""
    return runs_dir / task_name / "ledger.json"


def load_ledger(runs_dir: Path, task_name: str) -> Ledger:
    """Read a task's ledger, or start an empty one; ValueError when the file is not a ledger."""
    path = ledger_path(runs_dir, task_name)
    if not path.exists():
        return {"task": task_name, "arms": {}, "packet": None, "scorecard": None}
    ledger = read_json(path)
    try:
        check_shape(ledger, Ledger, "ledger")
    except ValueError as error:
        raise ValueError(f"Expected `{path}` to be a ledger, but {error}") from None
    return cast(Ledger, ledger)


def save_ledger(runs_dir: Path, task_name: str, ledger: Ledger) -> None:
    """Write the ledger beside the last one and rename it over that: no reader sees half of it."""
    path = ledger_path(runs_dir, task_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f"{path.name}.new")
    draft.write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    draft.replace(path)


def _is_ledger(path: Path) -> bool:
    """Whether a file holds a ledger, of this version or an earlier one, or the start of one."""
    try:
        content = read_json(path)
    except ValueError:  # version 1.2.0 left the start of one when it was stopped while writing
        return b'"arms"' in path.read_bytes()
    return isinstance(content, dict) and content.keys() >= {"task", "arms"}


def ledgers_in(arm_dir: Path) -> Iterator[Path]:
    """Yield each ledger among the files of an arm.

    What a file holds decides it: --runs gives the folder above a ledger any name, and an arm may
    have a ledger.json that is its own work.
    """
    for path in iter_files(arm_dir):
        if path.name == ledger_path(arm_dir, "").name and _is_ledger(path):
            yield path


def _created(lock: Path) -> bool:
    """Create the lock file, or return False when another command holds it."""
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        return False
    return True


def _take(lock: Path, wait: float) -> None:
    """Create the lock file as soon as no other command holds it, or ValueError after wait."""
    give_up = time.monotonic() + wait
    while not _created(lock):
        if time.monotonic() > give_up:
            raise ValueError(f"`{lock}` is held by another command; delete it if none is running")
        time.sleep(0.01)


@contextlib.contextmanager
def open_ledger(runs_dir: Path, task_name: str, wait: float = LOCK_WAIT) -> Iterator[Ledger]:
    """Yield a task's ledger to change, and save it when the block ends without an error.

    One command at a time can hold the lock file, so two arms can be graded at once and neither
    result is lost.
    """
    path = ledger_path(runs_dir, task_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(f"{path.name}.lock")
    _take(lock, wait)
    try:
        ledger = load_ledger(runs_dir, task_name)
        yield ledger
        save_ledger(runs_dir, task_name, ledger)
    finally:
        lock.unlink(missing_ok=True)


def record_result(
    ledger: Ledger, arm_dir: Path, leg: LegName, result: Result, task_dir: Path
) -> Arm:
    """File what one leg found under the arm it read, and return the arm's entry.

    A result names the files it rests on. For a caller that does not say, they are read now.
    """
    if "fingerprint" not in result:
        result = {**fingerprints(arm_dir, task_dir / LEG_TESTS[leg]), **result}
    arm = ledger["arms"].setdefault(arm_dir.name, {})
    arm["path"] = str(arm_dir.resolve())  # not as typed: that means nothing from another folder
    arm[leg] = result
    return arm
