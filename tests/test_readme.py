"""What the README shows is what the code holds and the recorded demo printed."""

from __future__ import annotations

import json
import re
import unittest

from helpers import ROOT

import eval_harness as harness

README = (ROOT / "README.md").read_text(encoding="utf-8")
STEP = re.compile(r"```bash\n(.*?)\n```\n\n```\n(.*?)\n```", re.DOTALL)


class TestReadme(unittest.TestCase):
    def test_the_walkthrough_shows_what_the_recorded_demo_printed(self) -> None:
        text = (ROOT / "demo" / "transcript.json").read_text(encoding="utf-8")
        printed = {entry["cmd"]: entry["out"].splitlines() for entry in json.loads(text)}
        walkthrough = README.split("## A run on the demo task")[1].split("\n## ")[0]
        commands = []
        for command_block, shown in STEP.findall(walkthrough):
            expected: list[str] = []
            for command in command_block.splitlines():
                has_log = command.split()[2] in ("check", "grade")  # the README leaves it out
                expected += printed[command][-1:] if has_log else printed[command]
                commands.append(command)
            with self.subTest(commands=command_block):
                self.assertEqual([line for line in shown.splitlines() if line], expected)
        self.assertEqual(commands, list(printed))

    def test_the_scorecard_it_shows_is_the_template(self) -> None:
        shown = README.split("```markdown\n")[1].split("```")[0]
        self.assertEqual(shown, harness.SCORECARD_TEMPLATE.format(task="<task>"))

    def test_the_time_limit_it_states_is_the_one_in_the_file_it_names(self) -> None:
        self.assertIn(f"One test run gets {harness.TEST_TIMEOUT} seconds.", README)
        limit = f"TEST_TIMEOUT = {harness.TEST_TIMEOUT}  #"
        self.assertIn("`TEST_TIMEOUT` in `eval_harness/runner.py`", README)
        self.assertIn(limit, (ROOT / "eval_harness" / "runner.py").read_text(encoding="utf-8"))

    def test_every_name_it_gives_in_the_package_is_there(self) -> None:
        names = re.findall(r"`eval_harness\.(\w+)`", README)
        self.assertEqual(names, ["run_tests"])
        for name in names:
            self.assertIn(name, harness.__all__)


if __name__ == "__main__":
    unittest.main()
