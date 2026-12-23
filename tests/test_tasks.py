"""Reading a task fixture, and noticing a run that rewrote one."""

from __future__ import annotations

import unittest

from helpers import VISIBLE_TEST, FolderTest

from eval_harness import check_fixture, fixture_fingerprint, load_task


class TestLoadTask(FolderTest):
    def test_a_task_is_its_manifest_and_its_folder(self) -> None:
        self.assertEqual(
            load_task(self.task_dir),
            {"name": "t", "seed": "seed-1", "judge_floor": 8, "dir": self.task_dir},
        )

    def test_a_number_as_the_seed_and_text_as_the_floor_are_read(self) -> None:
        self.manifest(name="t", seed=7, judge_floor="6")
        task = load_task(self.task_dir)
        self.assertEqual((task["seed"], task["judge_floor"]), ("7", 6))

    def test_every_missing_part_is_named(self) -> None:
        for path in sorted(self.task_dir.rglob("*"), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        parts = "SPEC.md, judge-brief.md, visible-tests, hidden-tests"
        with self.assertRaisesRegex(ValueError, f"to be a task fixture, missing: {parts}$"):
            load_task(self.task_dir)

    def test_a_task_without_a_manifest_is_refused(self) -> None:
        (self.task_dir / "task.json").unlink()
        with self.assertRaisesRegex(ValueError, "task.json` to exist"):
            load_task(self.task_dir)

    def test_a_manifest_that_is_no_object_is_refused(self) -> None:
        for content in ("5", "null", '"name"', "[]", '["name", "seed", "judge_floor"]'):
            with self.subTest(content):
                self.write("task/task.json", content)
                with self.assertRaisesRegex(ValueError, "task.json` to hold an object"):
                    load_task(self.task_dir)

    def test_a_manifest_that_leaves_a_field_out_is_refused(self) -> None:
        fields = {"name": "t", "seed": "s", "judge_floor": 8}
        for field in fields:
            with self.subTest(field):
                self.manifest(**{key: value for key, value in fields.items() if key != field})
                with self.assertRaisesRegex(ValueError, f"task.json` to declare `{field}`"):
                    load_task(self.task_dir)

    def test_a_name_that_is_not_a_plain_folder_name_is_refused(self) -> None:
        for name in ("../x", "/tmp/x", "a/b", "a/", ".", "..", "", " a", "a\nb", "\0", None, 5):
            with self.subTest(name=name):
                self.manifest(name=name, seed="s", judge_floor=8)
                with self.assertRaisesRegex(ValueError, "`name` to be a plain folder name"):
                    load_task(self.task_dir)

    def test_an_ordinary_name_is_taken_as_it_is(self) -> None:
        for name in ("word-wrap", "a b", ".hidden", "v1.2", "t\u00e2che", 'say "hi"'):
            with self.subTest(name):
                self.manifest(name=name, seed="s", judge_floor=8)
                self.assertEqual(load_task(self.task_dir)["name"], name)

    def test_a_floor_that_is_not_a_whole_number_is_refused(self) -> None:
        for floor in (None, True, 8.5, 8.0, [8], "abc", "", float("inf")):
            with self.subTest(floor=floor):
                self.manifest(name="t", seed="s", judge_floor=floor)
                with self.assertRaisesRegex(ValueError, "`judge_floor` to be a whole number"):
                    load_task(self.task_dir)


class TestCheckFixture(FolderTest):
    def test_tests_that_stay_as_they_were_pass(self) -> None:
        check_fixture(self.task_dir, fixture_fingerprint(self.task_dir))

    def test_a_change_in_either_test_folder_is_refused(self) -> None:
        for path in ("task/hidden-tests/test_value.py", "task/visible-tests/test_new.py"):
            with self.subTest(path):
                before = fixture_fingerprint(self.task_dir)
                self.write(path, VISIBLE_TEST)
                with self.assertRaisesRegex(ValueError, "rewritten while the arm ran"):
                    check_fixture(self.task_dir, before)


if __name__ == "__main__":
    unittest.main()
