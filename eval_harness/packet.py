"""The judging packet: two arms without their names, in an order that anyone can check."""

from __future__ import annotations

import random
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

from .files import arm_fingerprint, stage
from .records import SUBMISSIONS, Order, Packet, now
from .scorecard import SCORECARD_TEMPLATE
from .tasks import BRIEF, SPEC, Task


def blind_order(seed: str, arm_ids: Sequence[str]) -> list[str]:
    """Shuffle arms into submission slots, the same way every time for one seed.

    The seed is joined with the arm ids, so a different pair of arms gets an order of its own, and
    one run does not give away the next.
    """
    order = sorted(arm_ids)
    random.Random(f"{seed}|{'|'.join(order)}").shuffle(order)
    return order


def _fill(draft: Path, task: Task, arms: dict[str, Path], order: Order) -> None:
    """Write what the judge is given: both submissions, the spec, the brief and a blank card."""
    for slot in SUBMISSIONS:
        (draft / slot).mkdir(parents=True)
        stage(arms[order[slot]], draft / slot)
    for name in (SPEC, BRIEF):
        shutil.copyfile(task["dir"] / name, draft / name)
    scorecard = SCORECARD_TEMPLATE.format(task=task["name"])
    (draft / "scorecard.md").write_text(scorecard, encoding="utf-8")


def build_packet(
    task: Task,
    arm_dirs: Sequence[Path],
    runs_dir: Path,
    before_replacing: Callable[[], object] = lambda: None,
) -> Packet:
    """Write the folder the judge reads, and return the key that says which arm is which.

    The key goes into the ledger, one level above the packet, so whoever is given the packet's path
    is not given the key. before_replacing is called when the new packet is whole and before the
    last one goes: a command that is stopped in between must not leave a key to a packet that is
    half gone, or to another one.
    """
    arms = {arm_dir.name: arm_dir for arm_dir in arm_dirs}
    if len(arm_dirs) != 2 or len(arms) != 2:
        names = ", ".join(arm_dir.name for arm_dir in arm_dirs)
        raise ValueError(f"Expected two differently named arms, got `{names}`")
    # Before the copy: an arm that changes from here on no longer matches what the judge was given.
    fingerprints = {name: arm_fingerprint(arm_dir) for name, arm_dir in arms.items()}

    packet = runs_dir / task["name"] / "packet"
    draft = packet.with_name("packet.new")  # takes the place of the last packet once it is whole
    if draft.exists():
        shutil.rmtree(draft)
    first, second = blind_order(task["seed"], list(arms))
    order: Order = {"submission-1": first, "submission-2": second}
    _fill(draft, task, arms, order)
    before_replacing()
    if packet.exists():
        shutil.rmtree(packet)
    draft.rename(packet)
    return {
        "seed": task["seed"],
        "order": order,
        "packet": str(packet),
        "paths": {name: str(arm_dir.resolve()) for name, arm_dir in arms.items()},
        "fingerprints": fingerprints,
        "at": now(),
    }
