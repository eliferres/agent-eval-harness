"""Which test files run, and which ones a task's author has to be warned about."""

from __future__ import annotations

import unittest

from helpers import VISIBLE_TEST, FolderTest

from eval_harness import run_tests, undiscovered
from eval_harness.discovery import discovered


class TestDiscovery(FolderTest):
    def setUp(self) -> None:
        super().setUp()
        self.tests = self.root / "tests"
        for name in (
            "test_a.py",
            "testing.py",
            "tests-dashed.py",
            "edges_test.py",
            "package/test_b.py",
            "package/deep/test_c.py",
            "folder/test_d.py",
        ):
            self.write(f"tests/{name}", VISIBLE_TEST)
        self.write("tests/package/__init__.py", "")

    def test_a_file_runs_when_its_name_fits_and_its_folders_are_packages(self) -> None:
        self.assertEqual(discovered(self.tests), ["package/test_b.py", "test_a.py", "testing.py"])

    def test_the_run_takes_exactly_those_files(self) -> None:
        self.assertEqual(run_tests(self.arm(), self.tests)["ran"], 3)

    def test_the_rest_that_look_like_tests_are_listed(self) -> None:
        self.write("tests/checks.py", "from unittest import TestCase\n")
        self.write("tests/more_tests.py", "import pytest\n")
        self.write("tests/package/__init__.py", VISIBLE_TEST)
        self.assertEqual(
            undiscovered(self.tests),
            [
                "checks.py",
                "edges_test.py",
                "folder/test_d.py",
                "more_tests.py",
                "package/__init__.py",
                "package/deep/test_c.py",
                "tests-dashed.py",
            ],
        )

    def test_support_files_are_not_listed(self) -> None:
        self.write("support/helpers.py", "# import unittest is what the tests do\n")
        self.write("support/test_data.json", "{}")
        self.write("support/__init__.py", "")
        self.assertEqual(undiscovered(self.root / "support"), [])


if __name__ == "__main__":
    unittest.main()
