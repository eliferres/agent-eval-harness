"""Loading, changing and saving a ledger."""

from __future__ import annotations

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from helpers import FolderTest

from eval_harness import (
    Arm,
    Ledger,
    ledger_path,
    load_ledger,
    open_ledger,
    record_result,
    run_tests,
    save_ledger,
)

EMPTY: Ledger = {"task": "t", "arms": {}, "packet": None, "scorecard": None}
ORDER = {"submission-1": "arm-a", "submission-2": "arm-b"}
CARD = {
    "scores": {"submission-1": 8, "submission-2": 9},
    "winner": "submission-2",
    "graft_reviewed": True,
    "graft_notes": "nothing",
}


def without(record: dict[str, Any], field: str) -> dict[str, Any]:
    return {name: value for name, value in record.items() if name != field}


BAD_SHAPES: dict[str, object] = {
    "ledger is not an object": [],
    "ledger does not declare arms": {"task": "t"},
    "ledger.arms is not an object": {"arms": []},
    "ledger.arms.arm-a is not an object": {"arms": {"arm-a": 5}},
    "ledger.arms.arm-a.path is not text": {"arms": {"arm-a": {"path": 5}}},
    "ledger.arms.arm-a.visible is not an object": {"arms": {"arm-a": {"visible": True}}},
    "ledger.arms.a.hidden.ran is not a whole number": {"arms": {"a": {"hidden": {"ran": "5"}}}},
    "ledger.arms.a.hidden.ok is not true or false": {"arms": {"a": {"hidden": {"ok": 1}}}},
    "ledger.arms.a.blindness.leaks is not a list": {"arms": {"a": {"blindness": {"leaks": ""}}}},
    "ledger.packet does not declare order": {"arms": {}, "packet": {}},
    "ledger.packet.order does not declare submission-1, submission-2": {
        "arms": {},
        "packet": {"order": {}},
    },
    "ledger.packet.fingerprints.arm-a is not text": {
        "arms": {},
        "packet": {"order": ORDER, "fingerprints": {"arm-a": None}},
    },
    "ledger.scorecard does not declare graft_notes": {
        "arms": {},
        "scorecard": without(CARD, "graft_notes"),
    },
    "ledger.scorecard.scores is not an object": {"arms": {}, "scorecard": {**CARD, "scores": None}},
    "ledger.scorecard.winner is not one of submission-1, submission-2": {
        "arms": {},
        "scorecard": {**CARD, "winner": "arm-a"},
    },
}


class TestLoadLedger(FolderTest):
    def setUp(self) -> None:
        super().setUp()
        self.path = ledger_path(self.runs, "t")
        self.path.parent.mkdir(parents=True)

    def test_a_task_that_was_never_run_has_an_empty_ledger(self) -> None:
        self.assertEqual(load_ledger(self.runs, "t"), EMPTY)

    def test_a_ledger_that_an_older_version_wrote_is_read(self) -> None:
        ledgers: list[dict[str, Any]] = [
            {"arms": {}},
            {"task": "t", "arms": {"arm-a": {"visible": {"ok": True}}}, "packet": None},
            {"arms": {}, "packet": {"order": ORDER, "seed": 7}, "scorecard": CARD},
            {"arms": {}, "added_by_hand": [1]},
        ]
        for ledger in ledgers:
            with self.subTest(ledger=ledger):
                self.rewrite_ledger(ledger)
                self.assertEqual(load_ledger(self.runs, "t"), ledger)

    def test_a_file_that_is_no_ledger_is_refused_with_the_part_that_is_wrong(self) -> None:
        for problem, content in BAD_SHAPES.items():
            with self.subTest(problem):
                self.rewrite_ledger(content)
                with self.assertRaises(ValueError) as refused:
                    load_ledger(self.runs, "t")
                expected = f"Expected `{self.path}` to be a ledger, but {problem}"
                self.assertEqual(str(refused.exception), expected)


class TestSaveLedger(FolderTest):
    def test_it_makes_the_folder_of_a_task_that_was_never_run(self) -> None:
        save_ledger(self.runs, "t", EMPTY)
        self.assertEqual(load_ledger(self.runs, "t"), EMPTY)


class TestOpenLedger(FolderTest):
    def test_what_the_block_changes_is_saved(self) -> None:
        with open_ledger(self.runs, "t") as ledger:
            ledger["arms"]["arm-a"] = {"path": "/a"}
        saved = {**EMPTY, "arms": {"arm-a": {"path": "/a"}}}
        self.assertEqual(load_ledger(self.runs, "t"), saved)
        text = ledger_path(self.runs, "t").read_text(encoding="utf-8")
        self.assertEqual(text, json.dumps(saved, indent=2, sort_keys=True) + "\n")
        self.assertEqual([path.name for path in (self.runs / "t").iterdir()], ["ledger.json"])

    def test_an_error_in_the_block_changes_nothing(self) -> None:
        with open_ledger(self.runs, "t") as ledger:
            ledger["arms"]["arm-a"] = {}
        with self.assertRaises(KeyError), open_ledger(self.runs, "t") as ledger:
            ledger["arms"].clear()
            raise KeyError
        self.assertEqual(list(load_ledger(self.runs, "t")["arms"]), ["arm-a"])
        with open_ledger(self.runs, "t", wait=0):
            pass

    def test_no_change_is_lost_when_several_commands_write_at_once(self) -> None:
        def add(name: str) -> int:
            with open_ledger(self.runs, "t") as ledger:
                ledger["arms"][name] = {}
            return len(load_ledger(self.runs, "t")["arms"])

        with ThreadPoolExecutor(8) as pool:
            seen = list(pool.map(add, (f"arm-{number}" for number in range(40))))
        self.assertEqual(len(load_ledger(self.runs, "t")["arms"]), 40)
        self.assertGreaterEqual(min(seen), 1)

    def test_a_lock_that_is_never_released_is_named(self) -> None:
        with open_ledger(self.runs, "t"):
            with self.assertRaises(ValueError) as refused, open_ledger(self.runs, "t", wait=0.05):
                self.fail("the ledger was open already")
            self.assertRegex(str(refused.exception), "ledger.json.lock` is held by another command")
            self.assertTrue((self.runs / "t" / "ledger.json.lock").exists())


class TestRecordResult(FolderTest):
    def test_a_result_is_filed_under_the_arms_name_with_its_real_path(self) -> None:
        self.arm()
        link = self.root / "links" / "arm-a"
        link.parent.mkdir()
        link.symlink_to(self.root / "arm-a", target_is_directory=True)
        ledger: Ledger = {"arms": {}}
        result = run_tests(link, self.visible)
        arm = record_result(ledger, link, "visible", result, self.task_dir)
        self.assertEqual(arm, {"path": str(self.root / "arm-a"), "visible": result})
        self.assertEqual(ledger, {"arms": {"arm-a": arm}})

    def test_a_result_from_a_runner_that_took_no_fingerprints_is_given_them(self) -> None:
        arm_dir = self.arm()
        ours = run_tests(arm_dir, self.hidden)
        filed: Arm = record_result({"arms": {}}, arm_dir, "hidden", {"ok": True}, self.task_dir)
        prints = {
            "fingerprint": ours["fingerprint"],
            "tests_fingerprint": ours["tests_fingerprint"],
        }
        self.assertEqual(filed["hidden"], {"ok": True, **prints})


if __name__ == "__main__":
    unittest.main()
