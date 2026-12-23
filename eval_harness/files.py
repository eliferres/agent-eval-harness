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

# What the system says of a link that can lead nowhere: to itself, through a file, to no real name.
DEAD_LINK = (errno.ELOOP, errno.ENOTDIR, errno.ENAMETOOLONG)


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
        if error.errno not in DEAD_LINK:
            raise
        return ""  # no file, as a link to something that is not there is none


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
        target.unlink(missing_ok=True)  # neither a read-only file nor a link can be written over
        if way:
            target.symlink_to(way, target_is_directory=True)
        else:
            shutil.copy(path, target)  # with its mode, so that a script stays executable


def _rivals(arm_dir: Path, name: Path) -> Iterator[Path]:
    """Yield what an arm has at a name of the tests, and what Python would import in its place.

    Given `utils.py` and `utils/__init__.py`, it imports the package, whoever brought it.
    """
    if (arm_dir / name).exists():
        yield arm_dir / name
    module = name.parent if name.name == "__init__.py" else name.with_suffix("")
    if name.suffix != ".py" or not module.name:
        return
    package = arm_dir / module
    link = package.is_symlink() and package.is_dir()
    if link:  # what lies behind it stays; no matter if it is a package, the tests may make it one
        yield package
    for suffix in (".py", *EXTENSION_SUFFIXES):
        file, start = package.with_name(f"{package.name}{suffix}"), package / f"__init__{suffix}"
        if file.is_file():
            yield file
        if start.is_file() and not link:
            yield start


def _clashes(arm_dir: Path, tests_dir: Path) -> Iterator[tuple[Path, Path]]:
    """Yield each path of the tests that takes the place of something of the arm, with that.

    Two folders of one name are no clash: their files lie side by side in a run.
    """
    for path, _ in _work(tests_dir):
        name = path.relative_to(tests_dir)
        # From the top down, because a path that leads through a link names a file somewhere else.
        for folder in list(reversed(name.parents))[1:]:
            if (arm_dir / folder).is_symlink() or (arm_dir / folder).is_file():
                yield tests_dir / folder, arm_dir / folder
                break
        else:
            for own in _rivals(arm_dir, name):
                yield path, own


def _alike(test: Path, own: Path) -> bool:
    """Whether two files hold the same bytes, or two links to a folder lead the same way."""
    if test.is_dir() or own.is_dir():
        return test.is_symlink() and own.is_symlink() and os.readlink(test) == os.readlink(own)
    return test.read_bytes() == own.read_bytes()


def replaced(arm_dir: Path, tests_dir: Path) -> list[str]:
    """List what a run takes from the tests in place of something else that the arm has there."""
    names = (test for test, own in _clashes(arm_dir, tests_dir) if not _alike(test, own))
    return [test.relative_to(tests_dir).as_posix() for test in dict.fromkeys(names)]


def make_way(staged: Path, tests_dir: Path) -> None:
    """Delete what the tests take the place of in a staged arm."""
    for _, own in _clashes(staged, tests_dir):
        if own.is_dir() and not own.is_symlink():
            shutil.rmtree(own)
        else:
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
    Version 1.2.0 hashed paths and bytes alone, and a ledger from then still has to hold. The marker
    at the start keeps the two apart: no folder has the hash of one kind that another has of the
    other.
    """
    today, before = hashlib.sha256(b"with modes and links:"), hashlib.sha256()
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
