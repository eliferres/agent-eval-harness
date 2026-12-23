"""The process that runs the tests, started on its own."""

from __future__ import annotations

import subprocess
import sys
import unittest

from helpers import HIDDEN_TEST, RIGHT, ROOT, FolderTest, suite

COUNTED = """import sys
import unittest


class Counted(unittest.TestCase):
    def test_works(self):
        self.assertEqual(sys.argv[1:], [])

    @unittest.skip("not today")
    def test_is_skipped(self):
        self.fail()

    def test_skips_one_part(self):
        with self.subTest("a part"):
            self.skipTest("not this part")
        with self.subTest("another part"):
            pass

    def test_skips_every_part(self):
        with self.subTest("the only part"):
            self.skipTest("not this part")

    @unittest.expectedFailure
    def test_fails_as_expected(self):
        self.fail()


class Skipped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("nothing to test here")

    def test_never_starts(self):
        self.fail()


class Unstarted(unittest.TestCase):
    def run(self, result):  # Python 3.12.0 ends a skipped test that it did not start
        result.addSkip(self, "never started")
        result.stopTest(self)

    def test_never_starts(self):
        self.fail()
"""


class TestChild(FolderTest):
    def child(self, *files: str) -> tuple[int, str, str]:
        """Run the named files of the staged folder: the status, the report and the log."""
        report = self.root / "report"
        done = subprocess.run(
            [sys.executable, "-m", "eval_harness.child", str(self.root), str(report), *files],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        return done.returncode, report.read_text(), done.stderr

    def test_it_counts_the_tests_that_say_something(self) -> None:
        self.write("test_counted.py", COUNTED)
        status, report, log = self.child("test_counted.py")
        self.assertEqual((status, report), (0, "2 passed"), log)

    def test_a_part_that_fails_is_a_failure(self) -> None:
        self.write("solution.py", RIGHT)
        self.write("test_given.py", suite("with self.subTest('a part'):", "    self.fail()"))
        self.assertEqual(self.child("test_given.py")[:2], (1, "1 failed"))

    def test_the_log_names_each_test_by_its_id(self) -> None:
        self.write("solution.py", RIGHT)
        self.write("package/__init__.py", "")
        self.write("package/test_named.py", suite('"""A sentence."""', "self.fail()"))
        status, report, log = self.child("package/test_named.py")
        self.assertEqual((status, report), (1, "1 failed"))
        self.assertIn("package.test_named.Checks.test_answer ... FAIL\n", log)
        self.assertNotIn("A sentence", log)

    def test_only_the_files_it_was_given_run(self) -> None:
        self.write("solution.py", RIGHT)
        self.write("test_given.py", HIDDEN_TEST)
        for own in ("test_own.py", "tests/__init__.py", "tests/test_own.py"):
            self.write(own, suite("self.fail()"))
        self.assertEqual(self.child("test_given.py")[:2], (0, "1 passed"))

    def test_a_file_that_cannot_be_imported_is_one_failing_test(self) -> None:
        self.write("test_given.py", HIDDEN_TEST)
        for solution, error in (
            ("answer = missing\n", "NameError: name 'missing' is not defined"),
            ("import sys\nsys.exit(0)\n", "SystemExit: 0"),
            ("answer = = 1\n", "SyntaxError: invalid syntax"),
        ):
            with self.subTest(error):
                self.write("solution.py", solution)
                status, report, log = self.child("test_given.py")
                self.assertEqual((status, report), (1, "1 failed"))
                self.assertIn("ERROR: test_given\n", log)
                self.assertIn(f"\n{error}\n", log)
                self.assertEqual(log.count('  File "'), log.count(f'  File "{self.root}/'), log)

    def test_a_file_that_skips_itself_is_not_counted(self) -> None:
        self.write("test_given.py", "import unittest\n\nraise unittest.SkipTest('not here')\n")
        self.assertEqual(self.child("test_given.py")[:2], (0, "0 passed"))

    def test_a_folder_of_the_same_name_does_not_stand_in_for_a_test_file(self) -> None:
        self.write("test_given.py", HIDDEN_TEST)
        self.write("test_given/__init__.py", "import unittest\n")
        status, report, log = self.child("test_given.py")
        self.assertEqual((status, report), (1, "1 failed"))
        self.assertIn("ImportError: Expected `test_given` to be the task's, got `", log)

    def test_the_report_is_written_when_open_was_replaced(self) -> None:
        self.write("solution.py", f"import builtins\n\nbuiltins.open = None\n{RIGHT}")
        self.write("test_given.py", HIDDEN_TEST)
        self.assertEqual(self.child("test_given.py")[:2], (0, "1 passed"))

    def test_a_load_tests_function_gets_what_discovery_would_hand_it(self) -> None:
        choose = "\n\ndef load_tests(loader, tests, pattern):\n"
        choose += "    return tests if pattern == 'test*.py' else unittest.TestSuite()\n"
        self.write("solution.py", RIGHT)
        self.write("test_given.py", HIDDEN_TEST + choose)
        self.assertEqual(self.child("test_given.py")[:2], (0, "1 passed"))


if __name__ == "__main__":
    unittest.main()
