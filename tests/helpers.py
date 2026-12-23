"""Small builders shared by the tests. Every task and arm they make is real, on disk."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NamedTuple

import agent_eval
import eval_harness as harness

ROOT = Path(__file__).resolve().parent.parent

RIGHT = "def answer():\n    return 42\n"
WRONG = "def answer():\n    return 41\n"


def suite(*body: str, name: str = "test_answer") -> str:
    """The source of a test module with one test, whose body can use answer()."""
    lines = "".join(f"        {line}\n" for line in body)
    return (
        "import os\nimport subprocess\nimport sys\nimport unittest\n\nfrom solution import answer\n"
        f"\n\nclass Checks(unittest.TestCase):\n    def {name}(self):\n{lines}"
    )


VISIBLE_TEST = suite("self.assertIsInstance(answer(), int)")
HIDDEN_TEST = suite("self.assertEqual(answer(), 42)")

CARD = """# Scorecard - t

Judge: a colleague

## submission-1
Score: 4
Notes: misses an edge

## submission-2
Score: 9
Notes: clean

## verdict
Winner: submission-2
Graft reviewed: yes
Graft notes: nothing
"""


class Done(NamedTuple):
    """What one command did."""

    status: int
    out: str
    err: str


def eval_cli(*args: object) -> Done:
    """Run one agent-eval command in this process."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = agent_eval.main([str(arg) for arg in args])
    return Done(status, out.getvalue(), err.getvalue())


@contextlib.contextmanager
def started_as(program: str) -> Iterator[None]:
    """Run the block as if the user had typed program to start this process."""
    before = sys.argv[0]
    sys.argv[0] = program
    try:
        yield
    finally:
        sys.argv[0] = before


def ends_soon(pid: int) -> bool:
    """Whether a process is gone within five seconds."""
    for _ in range(500):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.01)
    return False


class FolderTest(unittest.TestCase):
    """A test with a folder of its own, which holds a task: a solution has to answer 42."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.runs = self.root / "runs"
        self.task_dir = self.root / "task"
        self.hidden = self.task_dir / harness.HIDDEN
        self.visible = self.task_dir / harness.VISIBLE
        self.write("task/SPEC.md", "# Task: t\n")
        self.write("task/judge-brief.md", "# Judge brief: t\n")
        self.write("task/visible-tests/test_shape.py", VISIBLE_TEST)
        self.write("task/hidden-tests/test_value.py", HIDDEN_TEST)
        self.manifest(name="t", seed="seed-1", judge_floor=8)

    def write(self, path: str, content: str | bytes) -> Path:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode() if isinstance(content, str) else content)
        return target

    def manifest(self, **fields: Any) -> None:
        self.write("task/task.json", json.dumps(fields))

    def arm(self, name: str = "arm-a", solution: str = RIGHT) -> Path:
        self.write(f"{name}/solution.py", solution)
        self.write(f"{name}/meta.json", json.dumps({"arm": Path(name).name}))
        return self.root / name

    def ledger(self) -> Any:
        return json.loads(harness.ledger_path(self.runs, "t").read_text(encoding="utf-8"))

    def rewrite_ledger(self, ledger: object) -> None:
        harness.ledger_path(self.runs, "t").write_text(json.dumps(ledger), encoding="utf-8")
