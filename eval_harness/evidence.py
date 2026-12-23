"""Whether a ledger still describes the files on disk, checked before any verdict is given."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from .files import accepted_fingerprints
from .ledger import LEG_TESTS
from .records import SUBMISSIONS, Ledger, LegName, Result
from .scorecard import check_card
from .tasks import HIDDEN, VISIBLE, Task

LEG_TITLES: dict[LegName, str] = {
    "visible": "visible tests",
    "blindness": "blindness check",
    "hidden": "hidden tests",
}
TEST_TITLES = {VISIBLE: "visible tests", HIDDEN: "hidden tests"}


def _stale_leg(
    arm_id: str,
    leg: LegName,
    result: Result,
    arm_now: tuple[str, str],
    tests_now: dict[str, tuple[str, str]],
) -> str | None:
    """Say why a result does not describe the files as they are now, or return None."""
    title, tests = LEG_TITLES[leg], LEG_TESTS[leg]
    if not result.get("fingerprint"):
        return (
            f"{arm_id} has a {title} result with no fingerprint, so it cannot be verified - "
            "re-run the legs"
        )
    if result["fingerprint"] not in arm_now:
        return f"{arm_id} changed after the {title} leg tested it - re-run the legs"
    if not result.get("tests_fingerprint"):
        return (
            f"{arm_id} has a {title} result with no fingerprint of the tests it ran, so it cannot "
            "be verified - re-run the legs"
        )
    if result["tests_fingerprint"] not in tests_now[tests]:
        return (
            f"{arm_id}: the {TEST_TITLES[tests]} changed after the {title} leg ran them - "
            "re-run the legs"
        )
    return None


def _stale_packed_arm(arm_id: str, folder: str, seen: str | None) -> str | None:
    """Say why an arm is not what the judge was given, or return None."""
    if not seen:
        return (
            f"{arm_id} went into the judging packet with no fingerprint, so what the judge saw "
            "cannot be verified - re-run pack"
        )
    if not folder or not Path(folder).is_dir():
        return (
            f"{arm_id} went into the judging packet and is not on disk now - re-run pack and record"
        )
    if seen not in accepted_fingerprints(Path(folder)):
        return f"{arm_id} changed after the judging packet was built - re-run pack and record"
    return None


def _stale_packet(ledger: Ledger, arm_id: str, given_dir: Path) -> Iterator[str | None]:
    """Check every arm in the packet, not only the one named: the scorecard compares the two."""
    packet = ledger.get("packet")
    if not packet or arm_id not in packet["order"].values():
        return
    folders = {name: arm.get("path", "") for name, arm in ledger["arms"].items()}
    folders.update(packet.get("paths", {}))  # version 1.2.0 did not record these
    folders[arm_id] = str(given_dir)
    seen = packet.get("fingerprints", {})
    for name in sorted(packet["order"][slot] for slot in SUBMISSIONS):
        yield _stale_packed_arm(name, folders.get(name, ""), seen.get(name))


def stale_results(ledger: Ledger, arm_id: str, given_dir: Path, task_dir: Path) -> list[str]:
    """List why the ledger does not describe the arm in given_dir as it is now; empty if it does.

    Arms are filed by folder name, so the folders are compared too. Otherwise a copy made elsewhere
    and then edited would be cleared by the untouched original.
    """
    arm = ledger["arms"].get(arm_id, {})
    recorded = {leg: result for leg in LEG_TITLES if (result := arm.get(leg))}
    if not recorded:
        return []
    path = arm.get("path", "")
    if not path or not Path(path).is_dir():
        return [f"{arm_id} is recorded at `{path}`, which is not there now - re-run the legs"]
    tested, given = Path(path).resolve(), given_dir.resolve()
    if tested != given:
        return [
            f"{arm_id} was tested at `{tested}`, not at `{given}` - "
            "re-run the legs against this directory"
        ]
    arm_now = accepted_fingerprints(given_dir)
    tests_now = {folder: accepted_fingerprints(task_dir / folder) for folder in TEST_TITLES}
    legs = [_stale_leg(arm_id, leg, result, arm_now, tests_now) for leg, result in recorded.items()]
    return list(filter(None, [*legs, *_stale_packet(ledger, arm_id, given_dir)]))


def refusals(ledger: Ledger, arm_dir: Path, task: Task) -> list[str]:
    """List every reason to give no verdict from a ledger; when there is none, read the legs."""
    reasons = stale_results(ledger, arm_dir.name, arm_dir, task["dir"])
    card = ledger.get("scorecard")
    if card:
        try:
            check_card(card, task["name"])
        except ValueError as error:
            reasons.append(
                f"the recorded scorecard fails a check record makes: {error} - re-run record"
            )
    return reasons
