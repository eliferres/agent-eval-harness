"""The four legs of the ship test."""

from __future__ import annotations

import unittest

from helpers import CARD, started_as

from eval_harness import Arm, Ledger, Result, parse_scorecard, ship_legs, short

TITLES = ["visible tests", "hidden tests", "blind judge", "graft review"]
GREEN: Arm = {
    "visible": {"ok": True, "ran": 3},
    "blindness": {"clean": True},
    "hidden": {"ok": True, "ran": 2},
}
RED_RESULTS: list[tuple[Result, str]] = [
    ({"ok": False, "ran": 3}, "failing"),
    ({"ok": False, "ran": 0}, "no tests ran"),
    ({"ok": True, "ran": 0}, "no tests ran"),
    ({"ok": True}, "no tests ran"),
    ({"ok": False, "ran": 0, "timed_out": True}, "timed out"),
]


def ledger(arm: Arm = GREEN, card: str = CARD) -> Ledger:
    """A ledger in which arm-a is green on all four legs, but for the results given."""
    return {
        "arms": {"arm-a": {**GREEN, **arm}},
        "packet": {"order": {"submission-1": "arm-b", "submission-2": "arm-a"}},
        "scorecard": parse_scorecard(card, "t"),
    }


class TestShipLegs(unittest.TestCase):
    def only_red(self, record: Ledger, floor: int = 8) -> tuple[str, str]:
        """The name and the detail of the one leg that is red for arm-a."""
        legs = ship_legs(record, "arm-a", floor)
        self.assertEqual([leg.name for leg in legs], TITLES)
        red = [(leg.name, leg.detail) for leg in legs if not leg.green]
        self.assertEqual(len(red), 1, legs)
        return red[0]

    def test_an_arm_with_everything_in_order_is_green_on_all_four(self) -> None:
        self.assertEqual(
            ship_legs(ledger(), "arm-a", 8),
            [
                ("visible tests", True, "3 passed"),
                ("hidden tests", True, "2 passed, blindness verified"),
                ("blind judge", True, "picked as submission-2, score 9/10 (floor 8)"),
                ("graft review", True, "recorded: nothing"),
            ],
        )

    def test_a_test_leg_is_red_unless_tests_ran_and_all_of_them_passed(self) -> None:
        for result, detail in RED_RESULTS:
            with self.subTest(result=result):
                visible = self.only_red(ledger({"visible": result}))
                self.assertEqual(visible, ("visible tests", detail))
                hidden = self.only_red(ledger({"hidden": result}))
                self.assertEqual(hidden, ("hidden tests", detail))

    def test_the_hidden_leg_needs_an_arm_that_holds_none_of_the_tests(self) -> None:
        red = self.only_red(ledger({"blindness": {"clean": False}}))
        self.assertEqual(red, ("hidden tests", "arm contains hidden tests"))
        with started_as("agent-eval"):
            red = self.only_red(ledger({"blindness": {}}))
        self.assertEqual(red, ("hidden tests", "never run (agent-eval grade)"))

    def test_an_arm_that_was_not_picked_needs_the_floor(self) -> None:
        for scored, floor in ((8, 8), (7, 7), (0, 0)):
            with self.subTest(scored=scored):
                card = CARD.replace("submission-1\nScore: 4", "submission-1\nScore: 9")
                card = card.replace("submission-2\nScore: 9", f"submission-2\nScore: {scored}")
                card = card.replace("Winner: submission-2", "Winner: submission-1")
                record = ledger(card=card)
                detail = f"not picked as submission-2, score {scored}/10 (floor"
                judge = ship_legs(record, "arm-a", floor)[2]
                self.assertEqual(judge, ("blind judge", True, f"{detail} {floor})"))
                red = self.only_red(record, floor + 1)
                self.assertEqual(red, ("blind judge", f"{detail} {floor + 1})"))

    def test_the_arm_the_judge_picked_needs_no_floor(self) -> None:
        judge = ship_legs(ledger(), "arm-a", 10)[2]
        self.assertEqual(judge[1:], (True, "picked as submission-2, score 9/10 (floor 10)"))

    def test_an_arm_the_judge_never_saw_is_red_whatever_the_floor(self) -> None:
        record = ledger()
        record["packet"] = {"order": {"submission-1": "arm-b", "submission-2": "arm-c"}}
        with started_as("agent-eval"):
            red = self.only_red(record, 0)
        detail = "not in the judged packet (agent-eval pack, then record)"
        self.assertEqual(red, ("blind judge", detail))

    def test_a_loser_nobody_read_for_ideas_is_red(self) -> None:
        red = self.only_red(ledger(card=CARD.replace("reviewed: yes", "reviewed: no")))
        self.assertEqual(red, ("graft review", "not reviewed"))

    def test_nothing_recorded_is_four_red_legs_that_say_what_to_run(self) -> None:
        for started, name in (("/usr/bin/agent-eval", "agent-eval"), ("agent_eval.py",) * 2):
            with self.subTest(started), started_as(started):
                legs = ship_legs({"arms": {}}, "arm-a", 8)
                self.assertEqual(
                    legs,
                    [
                        ("visible tests", False, f"never run ({name} check)"),
                        ("hidden tests", False, f"never run ({name} grade)"),
                        ("blind judge", False, f"no scorecard filed ({name} pack, then record)"),
                        ("graft review", False, "not recorded"),
                    ],
                )


class TestShort(unittest.TestCase):
    def test_a_text_is_cut_only_when_it_is_too_long(self) -> None:
        self.assertEqual(short("a" * 64), "a" * 64)
        self.assertEqual(short("a" * 65), "a" * 61 + "...")
        self.assertEqual(short("one two three", 10), "one two...")


if __name__ == "__main__":
    unittest.main()
