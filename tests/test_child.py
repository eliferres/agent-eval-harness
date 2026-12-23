"""The process that runs the tests, started on its own."""

from __future__ import annotations

import subprocess
import sys
import unittest

from helpers import HIDDEN_TEST, RIGHT, ROOT, FolderTest, suite

COUNTED = """import sys
import unittest


class Counted(unittest.TestCase):
    def test_passes(self):
        self.assertEqual(sys.argv[1:], [])

    @unittest.skip("not today")
    def test_is_skipped(self):
        self.fail()

    def test_skips_one_part(self):
        with self.subTest("a part"):
            self.skipTest("not this part")


class Skipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("nothing to test here")

    def test_never_starts(self):
        self.fail()
"""


class TestChild(FolderTest):
    def child(self, *files: str) -> tuple[int, str, str]:
        """Run the named files of the staged folder: the status, the count and the log."""
        count = self.root / "count"
        done = subprocess.run(
            [sys.executable, "-m", "eval_harness.child", str(self.root), str(count), *files],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        return done.returncode, count.read_text(), done.stderr

    def test_it_counts_the_tests_that_were_not_skipped(self) -> None:
        self.write("test_counted.py", COUNTED)
        status, count, log = self.child("test_counted.py")
        self.assertEqual((status, count), (0, "2"), log)

    def test_the_log_names_each_test_by_its_id(self) -> None:
        self.write("solution.py", RIGHT)
        self.write("package/__init__.py", "")
        self.write("package/test_named.py", suite('"""A sentence."""', "self.fail()"))
        status, count, log = self.child("package/test_named.py")
        self.assertEqual((status, count), (1, "1"))
        self.assertIn("package.test_named.Checks.test_answer ... FAIL\n", log)
        self.assertNotIn("A sentence", log)

    def test_only_the_files_it_was_given_run(self) -> None:
        self.write("solution.py", RIGHT)
        self.write("test_given.py", HIDDEN_TEST)
        for own in ("test_own.py", "tests/__init__.py", "tests/test_own.py"):
            self.write(own, suite("self.fail()"))
        self.assertEqual(self.child("test_given.py")[:2], (0, "1"))

    def test_a_file_that_cannot_be_imported_is_one_failing_test(self) -> None:
        self.write("test_given.py", HIDDEN_TEST)
        for solution, error in (
            ("answer = missing\n", "NameError: name 'missing' is not defined"),
            ("import sys\nsys.exit(0)\n", "SystemExit: 0"),
            ("answer = = 1\n", "SyntaxError: invalid syntax"),
        ):
            with self.subTest(error):
                self.write("solution.py", solution)
                status, count, log = self.child("test_given.py")
                self.assertEqual((status, count), (1, "1"))
                self.assertIn("ERROR: test_given\n", log)
                self.assertIn(f"\n{error}\n", log)
                self.assertEqual(log.count('  File "'), log.count(f'  File "{self.root}/'), log)

    def test_a_file_that_skips_itself_is_not_counted(self) -> None:
        self.write("test_given.py", "import unittest\n\nraise unittest.SkipTest('not here')\n")
        self.assertEqual(self.child("test_given.py")[:2], (0, "0"))

    def test_a_folder_of_the_same_name_does_not_stand_in_for_a_test_file(self) -> None:
        self.write("test_given.py", HIDDEN_TEST)
        self.write("test_given/__init__.py", "import unittest\n")
        status, count, log = self.child("test_given.py")
        self.assertEqual((status, count), (1, "1"))
        self.assertIn("ImportError: Expected `test_given` to be the task's, got `", log)


if __name__ == "__main__":
    unittest.main()
