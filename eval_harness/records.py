"""What a ledger holds, as types, and the check that a file on disk holds it.

The types are the schema. check_shape() reads them when a ledger is loaded, so a field declared here
is also a field that is checked. That is why Optional is spelled out: these annotations are
evaluated, and Python 3.9 cannot evaluate `Packet | None`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional, TypedDict, Union, get_args, get_origin, get_type_hints

LegName = Literal["visible", "blindness", "hidden"]
Slot = Literal["submission-1", "submission-2"]
SUBMISSIONS: tuple[Slot, Slot] = ("submission-1", "submission-2")

# One value for each slot. The slot names are not identifiers, so these cannot be classes.
Order = TypedDict("Order", {"submission-1": str, "submission-2": str})
Scores = TypedDict("Scores", {"submission-1": int, "submission-2": int})

JSON_NAMES = {
    dict: "an object",
    list: "a list",
    str: "text",
    int: "a whole number",
    bool: "true or false",
}


class Result(TypedDict, total=False):
    """What one leg found. An older version may have recorded less, so any field may be missing."""

    ok: bool  # a test leg: tests ran, and all of them passed
    ran: int
    timed_out: bool
    output: str
    clean: bool  # the blindness check: the arm holds no hidden test
    leaks: list[str]
    at: str
    fingerprint: str  # of the arm, before the leg read it
    tests_fingerprint: str  # of the test folder, before the leg read it


class Arm(TypedDict, total=False):
    """One arm: the folder its legs were run against, and what each of them found."""

    path: str
    visible: Result
    blindness: Result
    hidden: Result


class _PacketKey(TypedDict):
    order: Order


class Packet(_PacketKey, total=False):
    """The key to a judging packet: which arm sits in which slot, and what the judge was given."""

    seed: object  # text; a ledger of version 1.2.0 can hold any JSON value here
    packet: str
    paths: dict[str, str]  # where each arm was packed from
    fingerprints: dict[str, str]
    at: str


class _CardVerdict(TypedDict):
    scores: Scores
    winner: Slot
    graft_reviewed: bool
    graft_notes: str


class Scorecard(_CardVerdict, total=False):
    """A judge's filled scorecard. Version 1.1 recorded no task, so an old card may lack it."""

    task: str
    judge: str
    notes: dict[str, str]


class _LedgerArms(TypedDict):
    arms: dict[str, Arm]


class Ledger(_LedgerArms, total=False):
    """The audit trail of one task: every result, the packet's key and the scorecard."""

    task: str
    packet: Optional[Packet]  # noqa: UP045 - evaluated, on Python 3.9 as well
    scorecard: Optional[Scorecard]  # noqa: UP045 - evaluated, on Python 3.9 as well


def now() -> str:
    """Return the time as every record carries it."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_record(kind: Any) -> bool:
    return hasattr(kind, "__required_keys__")


def _part_kinds(value: dict[str, Any], kind: Any, where: str) -> dict[str, Any]:
    """Return the type each part of an object must have; a field no record names may be anything."""
    if not _is_record(kind):  # a dict[str, X]
        return dict.fromkeys(value, get_args(kind)[1])
    missing = sorted(kind.__required_keys__ - value.keys())
    if missing:
        raise ValueError(f"{where} does not declare {', '.join(missing)}")
    return {name: part for name, part in get_type_hints(kind).items() if name in value}


def check_shape(value: Any, kind: Any, where: str) -> None:
    """Raise ValueError naming the first part of value that is not of the type declared for it.

    kind is a type as the records above use them: a record, a dict of one type, an Optional, a
    Literal, a list or a plain type.
    """
    if get_origin(kind) is Union:  # an Optional: null stands for "nothing recorded yet"
        if value is not None:
            check_shape(value, get_args(kind)[0], where)
        return
    if get_origin(kind) is Literal:
        if value not in get_args(kind):
            raise ValueError(f"{where} is not one of {', '.join(get_args(kind))}")
        return
    expected = dict if _is_record(kind) else get_origin(kind) or kind
    if not isinstance(value, expected):
        raise ValueError(f"{where} is not {JSON_NAMES[expected]}")
    if expected is dict:
        for name, part in _part_kinds(value, kind, where).items():
            check_shape(value[name], part, f"{where}.{name}")
