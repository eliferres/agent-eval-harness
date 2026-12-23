"""The ship verdict: four legs, read from the ledger, and no ship while one of them is red."""

from __future__ import annotations

import os
import sys
from typing import NamedTuple

from .records import SUBMISSIONS, Arm, Ledger, Result


class Leg(NamedTuple):
    """One leg of the ship test."""

    name: str
    green: bool
    detail: str


def prog() -> str:
    """Return the name the command was started by, for a hint the reader can type again.

    That is `agent-eval` when installed, where there is no agent_eval.py to run.
    """
    return os.path.basename(sys.argv[0]) or "agent-eval"


def short(text: str, limit: int = 64) -> str:
    """Cut a text to a length that fits the line, with three dots for what is left out."""
    return text if len(text) <= limit else f"{text[: limit - 3].rstrip()}..."


def _is_green(result: Result) -> bool:
    """Whether tests ran and all of them passed; a result with no count is not evidence."""
    return result.get("ok", False) and result.get("ran", 0) > 0


def _red_detail(result: Result) -> str:
    if result.get("timed_out"):
        return "timed out"
    return "failing" if result.get("ran") else "no tests ran"


def _visible_leg(arm: Arm) -> Leg:
    result = arm.get("visible")
    if not result:
        return Leg("visible tests", False, f"never run ({prog()} check)")
    if not _is_green(result):
        return Leg("visible tests", False, _red_detail(result))
    return Leg("visible tests", True, f"{result['ran']} passed")


def _hidden_leg(arm: Arm) -> Leg:
    blindness, result = arm.get("blindness"), arm.get("hidden")
    if blindness and not blindness.get("clean"):
        return Leg("hidden tests", False, "arm contains hidden tests")
    if not blindness or not result:
        return Leg("hidden tests", False, f"never run ({prog()} grade)")
    if not _is_green(result):
        return Leg("hidden tests", False, _red_detail(result))
    return Leg("hidden tests", True, f"{result['ran']} passed, blindness verified")


def _judge_leg(ledger: Ledger, arm_id: str, judge_floor: int) -> Leg:
    card, packet = ledger.get("scorecard"), ledger.get("packet")
    if not card or not packet:
        return Leg("blind judge", False, f"no scorecard filed ({prog()} pack, then record)")
    slot = next((slot for slot in SUBMISSIONS if packet["order"][slot] == arm_id), None)
    if slot is None:
        return Leg("blind judge", False, f"not in the judged packet ({prog()} pack, then record)")
    picked, score = card["winner"] == slot, card["scores"][slot]
    outcome = "picked" if picked else "not picked"
    detail = f"{outcome} as {slot}, score {score}/10 (floor {judge_floor})"
    return Leg("blind judge", picked or score >= judge_floor, detail)


def _graft_leg(ledger: Ledger) -> Leg:
    card = ledger.get("scorecard")
    if not card:
        return Leg("graft review", False, "not recorded")
    if not card["graft_reviewed"]:
        return Leg("graft review", False, "not reviewed")
    return Leg("graft review", True, f"recorded: {short(card['graft_notes'])}")


def ship_legs(ledger: Ledger, arm_id: str, judge_floor: int) -> list[Leg]:
    """Return the four legs for one arm, which ships only when every one of them is green."""
    arm = ledger["arms"].get(arm_id, {})
    return [
        _visible_leg(arm),
        _hidden_leg(arm),
        _judge_leg(ledger, arm_id, judge_floor),
        _graft_leg(ledger),
    ]
