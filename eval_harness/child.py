"""The process that runs one staged arm's tests: STAGED_FOLDER REPORT TEST_FILE...

The harness starts this file by its text, with `python -c`, so nothing in the process names the
checkout the tests live in. unittest is imported here, before the staged folder can be imported
from, so an arm that ships its own unittest.py does not answer for its own run. Nothing else is: a
module that is loaded by then is the one the tests get, also when the arm has one of that name. On
Python 3.14, pathlib alone would hide an arm's glob.py.
"""

from __future__ import annotations

import os
import sys
import unittest

TYPE_CHECKING = False  # what a type checker looks for, without loading typing
if TYPE_CHECKING:
    from typing import Any

_open = open  # the arm or a test can replace the one in builtins, and the report comes after them

__unittest = True  # unittest leaves the frames of a module that says so out of a traceback


class FailedImport(unittest.TestCase):
    """Stands in for a test file that could not be imported: one test, which raises the error."""

    def __init__(self, module: str, error: BaseException) -> None:
        super().__init__("raise_error")
        self.module, self.error = module, error

    def id(self) -> str:
        """Name the file's module, as none of its tests has a name yet."""
        return self.module

    def raise_error(self) -> None:
        """Fail as the import did, or be skipped when it raised SkipTest."""
        raise self.error


def load(staged: str, file: str) -> unittest.TestCase | unittest.TestSuite:
    """Load the tests in one file, named from the staged folder and with a slash on any system.

    unittest's own discovery would also import every package of the arm and run the tests in it,
    and tests that an arm brings along prove nothing.
    """
    parts = file.split("/")
    name = ".".join(parts)[: -len(".py")]
    try:
        __import__(name)
        module = sys.modules[name]
        if module.__file__ != os.path.join(staged, *parts):
            raise ImportError(f"Expected `{name}` to be the task's, got `{module.__file__}`")
    except (Exception, SystemExit) as error:  # a script with no main guard ends the process
        return FailedImport(name, error)
    # The pattern is what discovery hands to a file with a load_tests function.
    return unittest.defaultTestLoader.loadTestsFromModule(module, pattern="test*.py")


class ById(unittest.TextTestResult):
    """Logs each test by its id, the same on every Python, and counts the ones that say something.

    A test that was skipped, as a whole or in each of its parts, says nothing about the arm, and
    neither does one that failed as expected.
    """

    def __init__(self, stream: Any, descriptions: bool, verbosity: int) -> None:
        super().__init__(stream, descriptions, verbosity)
        self.ran = 0
        self.current: unittest.TestCase | None = None
        self.seen: set[str] = set()  # what became of the current test and its parts

    def getDescription(self, test: unittest.TestCase) -> str:  # noqa: N802 - unittest's name
        """Name a test in the log as module.Class.method."""
        return test.id()

    def startTest(self, test: unittest.TestCase) -> None:  # noqa: N802 - unittest's name
        """Count a test until it is over."""
        super().startTest(test)
        self.ran += 1
        self.current, self.seen = test, set()

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:  # noqa: N802 - unittest's name
        """Note that the test, or one part of it, was skipped."""
        super().addSkip(test, reason)
        self.seen.add("skipped")

    def addSubTest(self, test: Any, subtest: Any, err: Any) -> None:  # noqa: N802 - unittest's name
        """Note that one part of the test ran."""
        super().addSubTest(test, subtest, err)
        self.seen.add("ran in part")

    def addExpectedFailure(self, test: Any, err: Any) -> None:  # noqa: N802 - unittest's name
        """Note that the test failed as expected."""
        super().addExpectedFailure(test, err)
        self.seen.add("failed as expected")

    def stopTest(self, test: unittest.TestCase) -> None:  # noqa: N802 - unittest's name
        """Take a test that said nothing off the count; a skipped class was never on it."""
        super().stopTest(test)
        silent = self.seen == {"skipped"} or "failed as expected" in self.seen
        if test is self.current and silent:
            self.ran -= 1


def main() -> int:
    """Run the tests, write how many ran and how they ended, and return 0 when all passed."""
    staged, report, *files = sys.argv[1:]
    del sys.argv[1:]  # so that the arm's code finds no arguments there
    sys.path.insert(0, staged)
    suite = unittest.TestSuite(load(staged, file) for file in files)
    result: Any = unittest.TextTestRunner(verbosity=2, resultclass=ById).run(suite)
    passed = result.wasSuccessful()
    with _open(report, "w", encoding="utf-8") as file:
        file.write(f"{result.ran} {'passed' if passed else 'failed'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
