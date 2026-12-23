"""Finding a copy of a hidden test in an arm."""

from __future__ import annotations

import unittest

from helpers import HIDDEN_TEST, FolderTest

from eval_harness import arm_fingerprint, check_blindness, contamination, load_task


class TestContamination(FolderTest):
    def test_an_arm_of_its_own_work_is_clean(self) -> None:
        self.assertEqual(contamination(self.arm(), self.hidden), [])

    def test_a_copy_is_named_with_the_test_it_matches(self) -> None:
        self.write("arm-a/notes/borrowed.txt", HIDDEN_TEST)
        self.assertEqual(
            contamination(self.arm(), self.hidden),
            ["notes/borrowed.txt matches hidden test test_value.py"],
        )

    def test_a_reformatted_copy_still_matches(self) -> None:
        lines = [f"{line} \u00a0\t" for line in HIDDEN_TEST.splitlines()]
        for ending in ("\n", "\r\n", "\n\n  \n"):
            with self.subTest(ending=ending):
                self.write("arm-a/borrowed.py", ending.join(lines))
                self.assertEqual(len(contamination(self.arm(), self.hidden)), 1)

    def test_a_copy_among_build_residue_is_found(self) -> None:
        self.write("arm-a/__pycache__/borrowed.py", HIDDEN_TEST)
        self.write("arm-a/borrowed.pyc", HIDDEN_TEST)
        found = [leak.split(" ")[0] for leak in contamination(self.arm(), self.hidden)]
        self.assertEqual(found, ["__pycache__/borrowed.py", "borrowed.pyc"])

    def test_an_arm_that_links_to_the_hidden_tests_is_not_called_clean(self) -> None:
        (self.arm() / "lib").symlink_to(self.hidden, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "lib` to lead to a folder inside"):
            contamination(self.root / "arm-a", self.hidden)

    def test_two_empty_files_are_not_a_copy(self) -> None:
        self.write("arm-a/__init__.py", "")
        self.write("task/hidden-tests/__init__.py", "\n\n   \n")
        self.assertEqual(contamination(self.arm(), self.hidden), [])

    def test_two_different_binary_files_are_not_a_copy(self) -> None:
        self.write("arm-a/logo.bin", b"\xffsame\xfe")
        self.write("task/hidden-tests/sample.bin", b"\xfdsame\xfc")
        self.assertEqual(contamination(self.arm(), self.hidden), [])

    def test_a_file_the_visible_tests_hold_as_well_is_not_hidden(self) -> None:
        for path in ("task/visible-tests", "task/hidden-tests", "arm-a"):
            self.write(f"{path}/cases.py", "WIDTHS = [1, 2]\n")
        self.assertEqual(contamination(self.arm(), self.hidden, self.visible), [])
        self.assertEqual(len(contamination(self.arm(), self.hidden)), 1)


class TestCheckBlindness(FolderTest):
    def test_the_result_says_what_was_found_and_what_it_rests_on(self) -> None:
        self.write("arm-a/borrowed.py", HIDDEN_TEST)
        result = check_blindness(self.arm(), load_task(self.task_dir))
        self.assertFalse(result["clean"])
        self.assertEqual(result["leaks"], ["borrowed.py matches hidden test test_value.py"])
        self.assertEqual(result["fingerprint"], arm_fingerprint(self.root / "arm-a"))
        self.assertEqual(result["tests_fingerprint"], arm_fingerprint(self.hidden))


if __name__ == "__main__":
    unittest.main()
