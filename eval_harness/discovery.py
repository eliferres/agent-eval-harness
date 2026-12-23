"""Which files of a test folder run, by the rules of unittest's test discovery."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from .files import iter_files

# What unittest accepts as the name of a module it can import.
MODULE_NAME = re.compile(r"[_a-z]\w*\.py$", re.IGNORECASE)
IMPORTS_UNITTEST = re.compile(rb"^\s*(?:import\s+unittest|from\s+unittest\b)", re.MULTILINE)


def _runs(path: Path, tests_dir: Path) -> bool:
    """Whether a file runs: its name fits, and every folder down to it is a package."""
    folders = path.relative_to(tests_dir).parents
    return (
        fnmatch.fnmatch(path.name, "test*.py")
        and MODULE_NAME.match(path.name) is not None
        and all((tests_dir / name / "__init__.py").is_file() for name in folders if name.name)
    )


def _looks_like_tests(path: Path) -> bool:
    """Whether a file is named for tests or imports unittest; the rest are support files."""
    if path.suffix != ".py":
        return False
    return "test" in path.name.lower() or IMPORTS_UNITTEST.search(path.read_bytes()) is not None


def discovered(tests_dir: Path) -> list[str]:
    """List the test files that run, relative to the folder and in the order they run in."""
    files = (path for path in iter_files(tests_dir) if _runs(path, tests_dir))
    return [path.relative_to(tests_dir).as_posix() for path in files]


def undiscovered(tests_dir: Path) -> list[str]:
    """List the files that look like tests and do not run.

    unittest skips them without a word. A misnamed file of edge cases then leaves its tests out,
    and the leg can go green on whatever trivial test is left.
    """
    files = (path for path in iter_files(tests_dir) if _looks_like_tests(path))
    skipped = (path for path in files if not _runs(path, tests_dir))
    return [path.relative_to(tests_dir).as_posix() for path in skipped]
