"""The files of an arm or a test folder: listing them, copying them, fingerprinting them."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import stat
from collections.abc import Iterator
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path

from .records import Result

# An arm may carry this file to name its author: the one thing the judge must never see.
META = "meta.json"

# Build residue, not work product: never staged, never fingerprinted.
SKIP_DIRS = frozenset({"__pycache__", ".pytest_cache", ".git"})
SKIP_NAMES = frozenset({".DS_Store"})


def _way(link: Path, root: Path) -> str:
    """Return where a link leads, as seen from its folder; ValueError when that is out of root."""
    target = link.resolve()
    if target != root and root not in target.parents:
        raise ValueError(
            f"Expected `{link}` to lead to a folder inside `{root}`, got `{target}` - "
            "put a copy in its place, or delete the link"
        )
    return Path(os.path.relpath(target, link.parent.resolve())).as_posix()


def _kind(entry: os.DirEntry[str]) -> str:
    """Return "file", "folder", "link" for a link to a folder, or "" for anything else."""
    try:
        if entry.is_dir():
            return "link" if entry.is_symlink() else "folder"
        return "file" if entry.is_file() else ""
    except OSError as error:
        if error.errno != errno.ELOOP:
            raise
        return ""  # a link that leads to itself is no file, as a link to nothing is none


def _walk(folder: Path, root: Path) -> Iterator[tuple[Path, str]]:
    """Yield each file under folder with "", and each link to a folder with the way it leads.

    Such a link is not followed. The files behind it are listed where they lie, and a few links
    from each folder to the next would list the same files under thousands of names.
    """
    with os.scandir(folder) as listing:
        entries = sorted(listing, key=lambda entry: entry.name)
    for entry in entries:
        path, kind = folder / entry.name, _kind(entry)
        if kind == "folder":
            yield from _walk(path, root)
        elif kind:
            yield path, _way(path, root) if kind == "link" else ""


def _work(root: Path) -> Iterator[tuple[Path, str]]:
    """Yield what an arm is made of, as _walk does: everything but build residue."""
    for path, way in _walk(root, root.resolve()):
        # Relative to root: an arm may itself sit under a folder named .git or __pycache__.
        parts = path.relative_to(root).parts
        residue = path.name in SKIP_NAMES or path.suffix == ".pyc"
        if not residue and SKIP_DIRS.isdisjoint(parts):
            yield path, way


def iter_all_files(root: Path) -> Iterator[Path]:
    """Yield every file under root in a stable order.

    A folder that cannot be read raises OSError, and a link to a folder outside of root raises
    ValueError: what was not read must not count as clean.
    """
    return (path for path, way in _walk(root, root.resolve()) if not way)


def iter_files(root: Path) -> Iterator[Path]:
    """Yield the files an arm is made of: all of them but build residue.

    The contamination check reads iter_all_files() instead, because residue is exactly where a
    copied test would be parked.
    """
    return (path for path, way in _work(root) if not way)


def stage(src: Path, dst: Path, skip_meta: bool = True) -> None:
    """Copy an arm or a test folder into dst, by default without any meta.json."""
    for path, way in list(_work(src)):  # listed first, because dst may be a folder inside src
        if skip_meta and path.name == META:
            continue
        target = dst / path.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        if way:
            target.symlink_to(way, target_is_directory=True)
            continue
        target.unlink(missing_ok=True)  # a read-only file cannot be written over
        shutil.copy(path, target)  # with its mode, so that a script stays executable


def _rivals(name: Path) -> list[Path]:
    """List the paths that Python could import in place of a file called name, itself included.

    Given `utils.py` and `utils/__init__.py`, it imports the package, whoever brought it.
    """
    module = name.parent if name.name == "__init__.py" else name.with_suffix("")
    if name.suffix != ".py" or not module.name:
        return [name]
    suffixes = (".py", *EXTENSION_SUFFIXES)
    files = [module.with_name(f"{module.name}{suffix}") for suffix in suffixes]
    return files + [module / f"__init__{suffix}" for suffix in suffixes]


def clashes(arm_dir: Path, tests_dir: Path) -> Iterator[tuple[Path, Path]]:
    """Yield each test file that takes the place of a file of the arm, with that file."""
    for path in iter_files(tests_dir):
        name = path.relative_to(tests_dir)
        for rival in _rivals(name):
            if (arm_dir / rival).is_file():
                yield path, arm_dir / rival


def replaced(arm_dir: Path, tests_dir: Path) -> list[str]:
    """List the test files that a run uses in place of a file of the arm with other content."""
    pairs = clashes(arm_dir, tests_dir)
    names = (test for test, own in pairs if test.read_bytes() != own.read_bytes())
    return [test.relative_to(tests_dir).as_posix() for test in dict.fromkeys(names)]


def make_way(staged: Path, tests_dir: Path) -> None:
    """Delete what the tests replace in a staged arm: files, and links where they have a folder."""
    for path in iter_files(tests_dir):
        # From the top down, because a path that leads through a link names a file somewhere else.
        for folder in reversed(path.relative_to(tests_dir).parents):
            if (staged / folder).is_symlink():
                (staged / folder).unlink()
    for _, own in clashes(staged, tests_dir):
        own.unlink()


def _packed(*fields: bytes) -> bytes:
    """Join fields so that they stay apart: each one is its length, a colon and its bytes.

    A file can hold any byte, so with a separator instead, one file could be folded into another
    without moving the hash.
    """
    return b"".join(b"%d:%b" % (len(field), field) for field in fields)


def accepted_fingerprints(folder: Path) -> tuple[str, str]:
    """Return the fingerprint of a folder, and the one that version 1.2.0 gave it.

    It is a hash of the path and the bytes of every file, of whether the file can be started, and
    of every link to a folder. It leaves out times, so a file that was only touched is no change.
    Version 1.2.0 hashed paths and bytes alone, and a ledger from then still has to hold.
    """
    today, before = hashlib.sha256(), hashlib.sha256()
    work = {path.relative_to(folder).as_posix(): (path, way) for path, way in _work(folder)}
    for name in sorted(work):
        path, way = work[name]
        # "surrogatepass", because Linux allows a file name that is not UTF-8
        encoded = name.encode("utf-8", "surrogatepass")
        if way:
            today.update(_packed(encoded, way.encode("utf-8", "surrogatepass"), b"link"))
            continue
        content = path.read_bytes()
        kind = b"program" if path.stat().st_mode & stat.S_IXUSR else b"file"
        today.update(_packed(encoded, content, kind))
        before.update(_packed(encoded, content))
    return today.hexdigest(), before.hexdigest()


def arm_fingerprint(arm_dir: Path) -> str:
    """Hash what an arm is made of. This ties a recorded result to the files that produced it."""
    return accepted_fingerprints(arm_dir)[0]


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
