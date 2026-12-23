"""The process that runs one staged arm's tests: STAGED_FOLDER COUNT_FILE TEST_FILE...

The harness starts this file by its text, with `python -c`, so nothing in the process names the
checkout the tests live in. unittest is imported here, before the staged folder can be imported
from, so an arm that ships its own unittest.py does not answer for its own run.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any, cast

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


def load(staged: Path, file: str) -> unittest.TestCase | unittest.TestSuite:
    """Load the tests in one file.

    unittest's own discovery would also import every package of the arm and run the tests in it,
    and tests that an arm brings along prove nothing.
    """
    name = ".".join(Path(file).with_suffix("").parts)
    try:
        __import__(name)
        module = sys.modules[name]
        if module.__file__ != str(staged / file):
            raise ImportError(f"Expected `{name}` to be the task's, got `{module.__file__}`")
    except (Exception, SystemExit) as error:  # a script with no main guard ends the process
        return FailedImport(name, error)
    return unittest.defaultTestLoader.loadTestsFromModule(module)


class ById(unittest.TextTestResult):
    """Logs each test by its id, the same on every Python, and counts the ones not skipped."""

    def __init__(self, stream: Any, descriptions: bool, verbosity: int) -> None:
        super().__init__(stream, descriptions, verbosity)
        self.ran = 0
        self.current: unittest.TestCase | None = None

    def getDescription(self, test: unittest.TestCase) -> str:  # noqa: N802 - unittest's name
        """Name a test in the log as module.Class.method."""
        return test.id()

    def startTest(self, test: unittest.TestCase) -> None:  # noqa: N802 - unittest's name
        """Count a test, and remember it for addSkip."""
        super().startTest(test)
        self.ran += 1
        self.current = test

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:  # noqa: N802 - unittest's name
        """Take a skipped test off the count; a skipped class or subtest was never on it."""
        super().addSkip(test, reason)
        if test is self.current:
            self.ran -= 1


def main() -> int:
    """Run the tests, write how many ran, and return 0 when all of them passed."""
    staged, count_file, *files = sys.argv[1:]
    del sys.argv[1:]  # the arm's code sees a command line with nothing on it
    sys.path.insert(0, staged)
    suite = unittest.TestSuite(load(Path(staged), file) for file in files)
    result = cast(ById, unittest.TextTestRunner(verbosity=2, resultclass=ById).run(suite))
    Path(count_file).write_text(str(result.ran), encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
