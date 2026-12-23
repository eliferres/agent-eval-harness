"""The judging packet: two arms without their names, in an order that anyone can check."""

from __future__ import annotations

import random
import shutil
from collections.abc import Sequence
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


def build_packet(task: Task, arm_dirs: Sequence[Path], runs_dir: Path) -> Packet:
    """Write the folder the judge reads, and return the key that says which arm is which.

    The key goes into the ledger, one level above the packet, so handing over the packet's path
    hands over no identities.
    """
    arms = {arm_dir.name: arm_dir for arm_dir in arm_dirs}
    if len(arm_dirs) != 2 or len(arms) != 2:
        names = ", ".join(arm_dir.name for arm_dir in arm_dirs)
        raise ValueError(f"Expected two differently named arms, got `{names}`")
    # Before anything is deleted or copied: an arm that cannot be read leaves the old packet whole,
    # and an arm that changes from here on no longer matches what the judge was given.
    fingerprints = {name: arm_fingerprint(arm_dir) for name, arm_dir in arms.items()}

    packet = runs_dir / task["name"] / "packet"
    if packet.exists():
        shutil.rmtree(packet)
    first, second = blind_order(task["seed"], list(arms))
    order: Order = {"submission-1": first, "submission-2": second}
    for slot in SUBMISSIONS:
        (packet / slot).mkdir(parents=True)
        stage(arms[order[slot]], packet / slot)
    for name in (SPEC, BRIEF):
        shutil.copyfile(task["dir"] / name, packet / name)
    scorecard = SCORECARD_TEMPLATE.format(task=task["name"])
    (packet / "scorecard.md").write_text(scorecard, encoding="utf-8")
    return {
        "seed": task["seed"],
        "order": order,
        "packet": str(packet),
        "paths": {name: str(arm_dir.resolve()) for name, arm_dir in arms.items()},
        "fingerprints": fingerprints,
        "at": now(),
    }
