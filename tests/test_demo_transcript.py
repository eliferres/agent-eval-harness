"""demo/transcript.json is replayed for real, and demo/terminal.svg is checked against it.

So the README's picture cannot drift from what the tool prints. Each recorded command runs with bash
in one fresh copy of the checkout; its combined output and its exit status must equal the record,
apart from the folder names and the time taken, which differ on every run. UPDATE_DEMO_TRANSCRIPT=1
rewrites the transcript from that real run, which is the only way it is ever regenerated.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple, TypedDict

from helpers import ROOT

TRANSCRIPT = ROOT / "demo" / "transcript.json"
PICTURE = ROOT / "demo" / "terminal.svg"
NOT_COPIED = (".git", "__pycache__", "*.egg-info", "build", "dist", ".venv", "runs")
SVG = "{http://www.w3.org/2000/svg}"
STAGING = re.compile(rf"(/private)?{re.escape(tempfile.gettempdir())}/tmp\w+")
DURATION = re.compile(r"^(Ran \d+ tests? in )[\d.]+s$", re.MULTILINE)


class Entry(TypedDict):
    """One recorded command, what it printed and its exit status."""

    cmd: str
    out: str
    status: int


class Drawn(NamedTuple):
    """A command in the picture, and the rows of output below it."""

    command: str
    rows: list[str]


def run_in(checkout: Path, command: str) -> Entry:
    """Run a command with the Python this suite runs on, and hide what differs on every run."""
    python = Path(sys.executable).parent
    done = subprocess.run(
        ["bash", "-c", command],
        cwd=checkout,
        env={**os.environ, "PATH": f"{python}{os.pathsep}{os.environ['PATH']}"},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    out = done.stdout
    for shown in (str(checkout.resolve()), str(checkout)):  # macOS: /var is /private/var
        out = out.replace(shown, "/path/to/checkout")
    out = DURATION.sub(r"\g<1>0.000s", STAGING.sub("/path/to/staging", out))
    return {"cmd": command, "out": out.rstrip("\n"), "status": done.returncode}


def replay(entries: list[Entry]) -> list[Entry]:
    """Run every command in a throwaway copy and return what it really did."""
    with tempfile.TemporaryDirectory() as folder:
        checkout = Path(folder) / "agent-eval-harness"
        shutil.copytree(ROOT, checkout, ignore=shutil.ignore_patterns(*NOT_COPIED))
        return [run_in(checkout, entry["cmd"]) for entry in entries]


def picture() -> list[Drawn]:
    """Read the commands in the picture, title bar aside.

    A command starts with a prompt; when it is wrapped, each row but the last ends in a backslash
    and the next one is indented by four spaces.
    """
    drawn: list[Drawn] = []
    for text in ET.parse(PICTURE).getroot().iter(f"{SVG}text"):
        spans = list(text.iter(f"{SVG}tspan"))
        row = text.text or ""
        if text.get("font-size"):
            continue
        if spans:
            drawn.append(Drawn(spans[-1].text or "", []))
        elif text.get("class") == "cmd":
            start = drawn.pop().command.removesuffix("\\")
            drawn.append(Drawn(start + row.strip(), []))
        else:
            drawn[-1].rows.append(row)
    return drawn


def full_line(row: str | None, line: str | None) -> str | None:
    """The printed line a row stands for: itself, or the line it starts when it ends in dots."""
    cut = row is not None and row.endswith("\u2026") and (line or "").startswith(row[:-1])
    return line if cut else row


class TestDemoTranscript(unittest.TestCase):
    recorded: list[Entry]
    replayed: list[Entry]

    @classmethod
    def setUpClass(cls) -> None:
        cls.recorded = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))
        cls.replayed = replay(cls.recorded)
        if os.environ.get("UPDATE_DEMO_TRANSCRIPT") == "1":
            TRANSCRIPT.write_text(json.dumps(cls.replayed, indent=2) + "\n", encoding="utf-8")
            cls.recorded = cls.replayed

    def test_each_command_prints_exactly_what_was_recorded(self) -> None:
        self.assertEqual(len(self.replayed), len(self.recorded))
        for want, got in zip(self.recorded, self.replayed):
            with self.subTest(command=want["cmd"]):
                self.assertEqual(got["out"], want["out"])
                self.assertEqual(got["status"], want["status"])

    def test_the_transcript_holds_no_machine_path(self) -> None:
        text = TRANSCRIPT.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"/(Users|home|tmp)/|/var/folders|/private/var")

    def test_the_picture_draws_the_first_commands_with_all_they_printed(self) -> None:
        drawn = picture()
        self.assertTrue(0 < len(drawn) <= len(self.recorded))
        for (command, rows), entry in zip(drawn, self.recorded):
            with self.subTest(command=command):
                self.assertEqual(command, entry["cmd"])
                printed = [line for line in entry["out"].splitlines() if line.strip()]
                shown = [full_line(row, line) for row, line in zip_longest(rows, printed)]
                self.assertEqual(shown, printed)


if __name__ == "__main__":
    unittest.main()
