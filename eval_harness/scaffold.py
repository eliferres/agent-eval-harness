"""Starting a new task: the files of a fixture, for its author to fill in."""

from __future__ import annotations

import json
import secrets
from pathlib import Path

from .tasks import BRIEF, HIDDEN, SPEC, TASK_MANIFEST, VISIBLE, check_floor, check_name

TEMPLATES = {
    SPEC: """# Task: {name}

What to build, precisely enough that two independent attempts are
comparable. State the entry point, the signature, and the rules.

## Rules

1.
2.

## Out of scope
""",
    BRIEF: """# Judge brief: {name}

Written BEFORE any arm runs, so the bar is not bent to fit the results.

**What good looks like here.** ...

**Score 0-10.** 8+ means it would pass review unchanged. Below 5 means
a rewrite is cheaper than a fix.

**Weigh, in order:** correctness against the spec, readability, error
handling at the boundary, restraint (no abstraction the task did not ask
for).

**Ignore:** formatting preferences, and any guess about who wrote what.
""",
    f"{VISIBLE}/test_visible.py": '''\
"""Tests the implementer may run. Keep them representative, not exhaustive."""

import unittest


class VisibleTest(unittest.TestCase):
    def test_placeholder(self):
        self.fail("write the visible tests for this task")
''',
    f"{HIDDEN}/test_hidden.py": '''\
"""Tests the implementer never sees. Put the edges here."""

import unittest


class HiddenTest(unittest.TestCase):
    def test_placeholder(self):
        self.fail("write the hidden edge tests for this task")
''',
}


def scaffold(task_dir: Path, name: str, judge_floor: int) -> None:
    """Write a new task fixture with a fresh seed; ValueError when the folder exists already."""
    if task_dir.exists():
        raise ValueError(f"{task_dir} already exists")
    check_name(name)
    floor = check_floor(judge_floor)
    manifest = {"name": name, "seed": secrets.token_hex(8), "judge_floor": floor}
    contents = {file: template.format(name=name) for file, template in TEMPLATES.items()}
    contents[TASK_MANIFEST] = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    for file, text in contents.items():
        path = task_dir / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
