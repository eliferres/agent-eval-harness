"""The files of an arm or a test folder: listing them, copying them, fingerprinting them."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

from .records import Result

# An arm may carry this file to name its author: the one thing the judge must never see.
META = "meta.json"

# Build residue, not work product: never staged, never fingerprinted.
SKIP_DIRS = frozenset({"__pycache__", ".pytest_cache", ".git"})
SKIP_NAMES = frozenset({".DS_Store"})


def _walk(folder: Path, above: tuple[Path, ...]) -> Iterator[Path]:
    """Yield the files under folder; above holds the real folders on the way down to it."""
    here = folder.resolve()
    if here in above:  # a link back to a folder that holds it
        return
    with os.scandir(folder) as listing:
        entries = sorted(listing, key=lambda entry: entry.name)
    for entry in entries:
        path = folder / entry.name
        if entry.is_dir():
            yield from _walk(path, (*above, here))
        elif entry.is_file():
            yield path


def iter_all_files(root: Path) -> Iterator[Path]:
    """Yield every file under root in a stable order, linked folders included.

    A folder that cannot be read raises OSError: what was not read must not count as clean.
    """
    return _walk(root, ())


def iter_files(root: Path) -> Iterator[Path]:
    """Yield the files an arm is made of: all of them but build residue.

    The contamination check reads iter_all_files() instead, because residue is exactly where a
    copied test would be parked.
    """
    for path in iter_all_files(root):
        # Relative to root: an arm may itself sit under a folder named .git or __pycache__.
        parts = path.relative_to(root).parts
        residue = path.name in SKIP_NAMES or path.suffix == ".pyc"
        if not residue and SKIP_DIRS.isdisjoint(parts):
            yield path


def stage(src: Path, dst: Path, skip_meta: bool = True) -> None:
    """Copy an arm or a test folder into dst, by default without any file that names an author."""
    for path in list(iter_files(src)):  # listed first, because dst may be a folder inside src
        if skip_meta and path.name == META:
            continue
        target = dst / path.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.unlink(missing_ok=True)  # a read-only file cannot be written over
        shutil.copy(path, target)  # with its mode, so that a script stays executable


def replaced(arm_dir: Path, tests_dir: Path) -> list[str]:
    """List the arm's files that a run swaps for a test file of the same name and other content."""
    names = (path.relative_to(tests_dir) for path in iter_files(tests_dir))
    return [
        name.as_posix()
        for name in names
        if (arm_dir / name).is_file()
        and (arm_dir / name).read_bytes() != (tests_dir / name).read_bytes()
    ]


def arm_fingerprint(arm_dir: Path) -> str:
    """Hash every file's relative path and bytes, in order.

    Names and bytes only, never times or modes, so an arm hashes the same on another machine and
    after a copy. This ties a recorded result to the files that produced it.

    Each field goes in as its length, a colon and its bytes. A file can hold any byte, so with a
    separator instead, one file could be folded into another without moving the hash.
    """
    digest = hashlib.sha256()
    files = {path.relative_to(arm_dir).as_posix(): path for path in iter_files(arm_dir)}
    for name in sorted(files):
        # "surrogatepass", because Linux allows a file name that is not UTF-8
        for field in (name.encode("utf-8", "surrogatepass"), files[name].read_bytes()):
            digest.update(b"%d:" % len(field))
            digest.update(field)
    return digest.hexdigest()


def fingerprints(arm_dir: Path, tests_dir: Path) -> Result:
    """Fingerprint both sides of a leg. Taken before it reads them, so a later change shows."""
    return {
        "fingerprint": arm_fingerprint(arm_dir),
        "tests_fingerprint": arm_fingerprint(tests_dir),
    }


def read_json(path: Path) -> object:
    """Read a JSON file; ValueError names a file that does not hold JSON."""
    try:
        return json.loads(path.read_bytes())
    except (ValueError, RecursionError) as error:  # not UTF-8, or nested too deep, included
        raise ValueError(f"Expected `{path}` to be valid JSON: {error}") from error
