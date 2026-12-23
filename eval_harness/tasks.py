"""A task fixture: a folder with the spec, the judge's brief, both test folders and the seed."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import TypedDict

from .files import arm_fingerprint, read_json

SPEC = "SPEC.md"
BRIEF = "judge-brief.md"
VISIBLE = "visible-tests"
HIDDEN = "hidden-tests"
TASK_MANIFEST = "task.json"


class Task(TypedDict):
    """A task: what its manifest declares, and the folder it was read from."""

    name: str
    seed: str
    judge_floor: int  # an arm the judge did not pick still passes with this score
    dir: Path


def check_name(name: object) -> str:
    """Return a task's name, or raise ValueError when it is not a plain folder name.

    The name becomes a folder under runs/, and pack replaces a folder inside that one, so a name
    such as `../x` would reach outside runs/. It is also the title of a scorecard, which is a line.
    """
    if (
        not isinstance(name, str)
        or name in ("", "..")
        or name != Path(name).name
        or name != name.strip()
        or not name.isprintable()
    ):
        raise ValueError(f"Expected the task's `name` to be a plain folder name, got `{name!r}`")
    return name


def check_floor(floor: object) -> int:
    """Return a judge floor, given as a number or as text; ValueError when no judge could score it.

    So 8.5 is not rounded down, and a percentage such as 80 is not taken for a score.
    """
    with contextlib.suppress(ValueError):  # what float() raises for a text that is no number
        score = float(str(floor))
        if score in range(11):
            return int(score)
    raise ValueError(f"Expected `judge_floor` to be a whole number from 0 to 10, got `{floor}`")


def _read_manifest(path: Path) -> dict[str, object]:
    """Read task.json; ValueError when it does not declare everything a task needs."""
    if not path.is_file():
        raise ValueError(f"Expected `{path}` to exist (holds the shuffle seed)")
    manifest = read_json(path)
    if not isinstance(manifest, dict):
        raise ValueError(f"Expected `{path}` to hold an object")
    for key in ("name", "seed", "judge_floor"):
        if key not in manifest:
            raise ValueError(f"Expected `{path}` to declare `{key}`")
    return manifest


def load_task(task_dir: Path) -> Task:
    """Read a task fixture; ValueError says what is missing from it or wrong in its manifest."""
    missing = [name for name in (SPEC, BRIEF) if not (task_dir / name).is_file()]
    missing += [name for name in (VISIBLE, HIDDEN) if not (task_dir / name).is_dir()]
    if missing:
        raise ValueError(
            f"Expected `{task_dir}` to be a task fixture, missing: {', '.join(missing)}"
        )
    path = task_dir / TASK_MANIFEST
    manifest = _read_manifest(path)
    try:
        name, floor = check_name(manifest["name"]), check_floor(manifest["judge_floor"])
    except ValueError as error:
        raise ValueError(f"{error} in `{path}`") from None
    return {"name": name, "seed": str(manifest["seed"]), "judge_floor": floor, "dir": task_dir}


def fixture_fingerprint(task_dir: Path) -> tuple[str, str]:
    """Fingerprint both of a task's test folders, to be compared again after a run."""
    return arm_fingerprint(task_dir / VISIBLE), arm_fingerprint(task_dir / HIDDEN)


def check_fixture(task_dir: Path, before: tuple[str, str]) -> None:
    """Raise ValueError when a run changed the task's tests.

    An arm's code runs while the tests lie on disk, and an arm that edits the tests it is judged by
    poisons the fixture for every later run of every arm.
    """
    if fixture_fingerprint(task_dir) != before:
        raise ValueError(
            f"Expected the tests in `{task_dir}` to be the tests the run started with: they were "
            "rewritten while the arm ran, so this result is worthless and the fixture needs "
            "restoring"
        )
