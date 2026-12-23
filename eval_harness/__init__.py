"""The core of a blind two-arm evaluation: staging, test runs, the judging packet, the verdict.

An arm is a folder, produced by whatever agent, tool or person you point at the spec. The harness
never calls a model. agent_eval.py is the command line on top of this package.
"""

from __future__ import annotations

from .blindness import check_blindness, contamination
from .discovery import undiscovered
from .evidence import refusals, stale_results
from .files import META, arm_fingerprint, fingerprints, iter_files, replaced, stage
from .ledger import (
    ledger_path,
    ledgers_in,
    load_ledger,
    open_ledger,
    record_result,
    save_ledger,
)
from .packet import blind_order, build_packet
from .records import SUBMISSIONS, Arm, Ledger, Packet, Result, Scorecard
from .runner import TEST_TIMEOUT, run_tests
from .scaffold import scaffold
from .scorecard import SCORECARD_TEMPLATE, parse_scorecard
from .tasks import (
    BRIEF,
    HIDDEN,
    SPEC,
    TASK_MANIFEST,
    VISIBLE,
    Task,
    check_fixture,
    check_floor,
    fixture_fingerprint,
    load_task,
)
from .verdict import Leg, ship_legs, short
from .version import __version__

__all__ = [
    "BRIEF",
    "HIDDEN",
    "META",
    "SCORECARD_TEMPLATE",
    "SPEC",
    "SUBMISSIONS",
    "TASK_MANIFEST",
    "TEST_TIMEOUT",
    "VISIBLE",
    "Arm",
    "Ledger",
    "Leg",
    "Packet",
    "Result",
    "Scorecard",
    "Task",
    "__version__",
    "arm_fingerprint",
    "blind_order",
    "build_packet",
    "check_blindness",
    "check_fixture",
    "check_floor",
    "contamination",
    "fingerprints",
    "fixture_fingerprint",
    "iter_files",
    "ledger_path",
    "ledgers_in",
    "load_ledger",
    "load_task",
    "open_ledger",
    "parse_scorecard",
    "record_result",
    "refusals",
    "replaced",
    "run_tests",
    "save_ledger",
    "scaffold",
    "ship_legs",
    "short",
    "stage",
    "stale_results",
    "undiscovered",
]
