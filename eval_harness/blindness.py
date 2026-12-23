"""The blindness check: an arm that holds a copy of a hidden test is not graded."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .files import fingerprints, iter_all_files, iter_files
from .records import Result, now
from .tasks import HIDDEN, VISIBLE, Task


def content_hash(path: Path) -> str | None:
    """Hash a file without its blank lines and trailing spaces; None when nothing is left.

    So a reformatted copy of a hidden test still matches. One that was retyped does not: the check
    catches the copy, which is the leak that really happens. Two files with nothing in them, such
    as empty __init__.py files, say nothing about where either came from.
    """
    # "surrogateescape" keeps every byte that is not UTF-8, so two binary files stay different.
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    body = "\n".join(filter(None, map(str.rstrip, text.splitlines())))
    return hashlib.sha256(body.encode("utf-8", "surrogateescape")).hexdigest() if body else None


def contamination(arm_dir: Path, hidden_dir: Path, visible_dir: Path | None = None) -> list[str]:
    """List the arm's files that are copies of hidden tests.

    A file that the visible tests hold as well, such as a helper both folders need, was handed to
    the arm and is not hidden.
    """
    shown = {content_hash(path) for path in iter_files(visible_dir)} if visible_dir else set()
    hidden = {
        digest: path.name
        for path in iter_files(hidden_dir)
        if (digest := content_hash(path)) and digest not in shown
    }
    return [
        f"{path.relative_to(arm_dir)} matches hidden test {hidden[digest]}"
        for path in iter_all_files(arm_dir)
        if (digest := content_hash(path)) in hidden
    ]


def check_blindness(arm_dir: Path, task: Task) -> Result:
    """Look for the task's hidden tests in an arm."""
    rests_on = fingerprints(arm_dir, task["dir"] / HIDDEN)
    leaks = contamination(arm_dir, task["dir"] / HIDDEN, task["dir"] / VISIBLE)
    return {"clean": not leaks, "leaks": leaks, "at": now(), **rests_on}
