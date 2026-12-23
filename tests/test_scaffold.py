"""Scaffolding a new task."""

from __future__ import annotations

import json
import unittest

from helpers import FolderTest

from eval_harness import load_task, run_tests, scaffold


class TestScaffold(FolderTest):
    def test_a_scaffold_is_a_task_with_a_seed_of_its_own(self) -> None:
        for name in ("one", "two"):
            scaffold(self.root / name, name, 7)
        one, two = load_task(self.root / "one"), load_task(self.root / "two")
        self.assertEqual((one["name"], one["judge_floor"]), ("one", 7))
        self.assertRegex(one["seed"], r"^[0-9a-f]{16}$")
        self.assertNotEqual(one["seed"], two["seed"])
        self.assertIn("# Task: one\n", (self.root / "one" / "SPEC.md").read_text())
        self.assertIn("# Judge brief: one\n", (self.root / "one" / "judge-brief.md").read_text())

    def test_any_name_reads_back_as_it_was_given(self) -> None:
        for number, name in enumerate(('say "hi"', "back\\new", "t\u00e2che", "{name}")):
            with self.subTest(name):
                scaffold(self.root / str(number), name, 8)
                self.assertEqual(load_task(self.root / str(number))["name"], name)

    def test_the_manifest_keeps_an_accent_readable(self) -> None:
        scaffold(self.root / "new", "t\u00e2che", 8)
        text = (self.root / "new" / "task.json").read_text(encoding="utf-8")
        self.assertIn('"name": "t\u00e2che"', text)
        self.assertEqual(list(json.loads(text)), ["name", "seed", "judge_floor"])

    def test_its_tests_fail_until_they_are_written(self) -> None:
        scaffold(self.root / "new", "new", 8)
        for folder in ("visible-tests", "hidden-tests"):
            with self.subTest(folder):
                result = run_tests(self.arm(), self.root / "new" / folder)
                self.assertEqual((result["ok"], result["ran"]), (False, 1))

    def test_a_folder_that_is_there_is_left_alone(self) -> None:
        with self.assertRaisesRegex(ValueError, "task already exists$"):
            scaffold(self.task_dir, "t", 8)
        self.assertEqual(load_task(self.task_dir)["seed"], "seed-1")

    def test_a_name_or_a_floor_that_load_task_would_refuse_writes_nothing(self) -> None:
        for name, floor, message in (("../x", 8, "plain folder name"), ("x", 80, "from 0 to 10")):
            with self.subTest(name), self.assertRaisesRegex(ValueError, message):
                scaffold(self.root / "new", name, floor)
            self.assertFalse((self.root / "new").exists())


if __name__ == "__main__":
    unittest.main()
