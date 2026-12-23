"""Whether a ledger still describes the files on disk."""

from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path

from helpers import CARD, VISIBLE_TEST, WRONG, FolderTest

from eval_harness import (
    Ledger,
    Result,
    build_packet,
    check_blindness,
    load_task,
    parse_scorecard,
    record_result,
    refusals,
    run_tests,
    stale_results,
)
from eval_harness.files import accepted_fingerprints
from eval_harness.ledger import LEG_TESTS
from eval_harness.records import LegName

CHANGED = [
    "arm-a changed after the visible tests leg tested it - re-run the legs",
    "arm-a changed after the blindness check leg tested it - re-run the legs",
    "arm-a changed after the hidden tests leg tested it - re-run the legs",
    "arm-a changed after the judging packet was built - re-run pack and record",
]


class EvidenceTest(FolderTest):
    """A test that starts from a ledger in which every result describes the files on disk."""

    def setUp(self) -> None:
        super().setUp()
        self.arm_a, self.arm_b = self.arm("arm-a"), self.arm("arm-b", WRONG)
        self.task = load_task(self.task_dir)
        self.ledger_now: Ledger = {"task": "t", "arms": {}}
        self.run_legs()
        self.pack()
        self.ledger_now["scorecard"] = parse_scorecard(CARD, "t")

    def run_legs(self) -> None:
        results: dict[LegName, Result] = {
            "visible": run_tests(self.arm_a, self.visible),
            "blindness": check_blindness(self.arm_a, self.task),
            "hidden": run_tests(self.arm_a, self.hidden),
        }
        for leg, result in results.items():
            record_result(self.ledger_now, self.arm_a, leg, result, self.task_dir)

    def legs(self) -> dict[LegName, Result]:
        arm = self.ledger_now["arms"]["arm-a"]
        return {"visible": arm["visible"], "blindness": arm["blindness"], "hidden": arm["hidden"]}

    def pack(self) -> None:
        self.ledger_now["packet"] = build_packet(self.task, [self.arm_a, self.arm_b], self.runs)

    def stale(self, arm_dir: Path | None = None) -> list[str]:
        folder = arm_dir or self.arm_a
        return stale_results(self.ledger_now, folder.name, folder, self.task_dir)


class TestStaleResults(EvidenceTest):
    def test_nothing_is_stale_while_the_files_stay_as_they_were(self) -> None:
        self.assertEqual(self.stale(), [])
        os.utime(self.arm_a / "solution.py", (0, 0))
        self.assertEqual(self.stale(), [])

    def test_an_arm_with_no_result_has_nothing_to_be_stale(self) -> None:
        self.assertEqual(self.stale(self.arm("arm-c")), [])

    def test_an_arm_that_was_never_packed_has_its_legs_checked(self) -> None:
        self.ledger_now["packet"] = None
        self.assertEqual(self.stale(), [])
        self.write("arm-a/solution.py", WRONG)
        self.assertEqual(self.stale(), CHANGED[:3])

    def test_an_edit_to_the_arm_outruns_every_leg_and_the_packet(self) -> None:
        (self.arm_a / "solution.py").chmod(0o755)
        self.assertEqual(self.stale(), CHANGED)
        self.run_legs()
        self.pack()
        self.write("arm-a/solution.py", WRONG)
        self.assertEqual(self.stale(), CHANGED)
        self.run_legs()
        self.assertEqual(self.stale(), CHANGED[3:])

    def test_a_ledger_from_version_1_2_0_holds_until_the_bytes_change(self) -> None:
        for leg, result in self.legs().items():
            result["fingerprint"] = accepted_fingerprints(self.arm_a)[1]
            result["tests_fingerprint"] = accepted_fingerprints(self.task_dir / LEG_TESTS[leg])[1]
        packet = self.ledger_now["packet"]
        assert packet is not None
        for arm in (self.arm_a, self.arm_b):
            packet["fingerprints"][arm.name] = accepted_fingerprints(arm)[1]
            (arm / "solution.py").chmod(0o755)
        self.assertEqual(self.stale(), [])
        self.write("arm-a/solution.py", WRONG)
        self.assertEqual(self.stale(), CHANGED)

    def test_an_edit_to_the_hidden_tests_outruns_the_legs_that_read_them(self) -> None:
        self.write("task/hidden-tests/test_value.py", VISIBLE_TEST)
        self.assertEqual(
            self.stale(),
            [
                "arm-a: the hidden tests changed after the blindness check leg ran them - "
                "re-run the legs",
                "arm-a: the hidden tests changed after the hidden tests leg ran them - "
                "re-run the legs",
            ],
        )

    def test_a_result_with_no_fingerprint_cannot_be_verified(self) -> None:
        arm = self.ledger_now["arms"]["arm-a"]
        del arm["visible"]["fingerprint"], arm["hidden"]["tests_fingerprint"]
        self.assertEqual(
            self.stale(),
            [
                "arm-a has a visible tests result with no fingerprint, so it cannot be verified - "
                "re-run the legs",
                "arm-a has a hidden tests result with no fingerprint of the tests it ran, "
                "so it cannot be verified - re-run the legs",
            ],
        )

    def test_a_copy_of_the_arm_elsewhere_is_not_the_arm_that_was_tested(self) -> None:
        copy = shutil.copytree(self.arm_a, self.root / "elsewhere" / "arm-a")
        self.assertEqual(
            self.stale(copy),
            [
                f"arm-a was tested at `{self.arm_a}`, not at `{copy}` - "
                "re-run the legs against this directory"
            ],
        )

    def test_an_arm_that_moved_is_named_with_the_folder_it_left(self) -> None:
        moved = self.arm_a.rename(self.root / "moved")
        problem = "which is not there now - re-run the legs"
        for path in (str(self.arm_a), ""):
            with self.subTest(path=path):
                self.ledger_now["arms"]["arm-a"]["path"] = path
                found = stale_results(self.ledger_now, "arm-a", moved, self.task_dir)
                self.assertEqual(found, [f"arm-a is recorded at `{path}`, {problem}"])


class TestStalePacket(EvidenceTest):
    def test_an_edit_to_the_other_arm_outruns_the_packet(self) -> None:
        self.write("arm-b/solution.py", "")
        problem = "arm-b changed after the judging packet was built - re-run pack and record"
        self.assertEqual(self.stale(), [problem])

    def test_the_other_arm_has_to_be_where_it_was_packed(self) -> None:
        shutil.rmtree(self.arm_b)
        problem = "went into the judging packet and is not on disk now - re-run pack and record"
        self.assertEqual(self.stale(), [f"arm-b {problem}"])

    def test_the_other_arm_may_have_been_tested_in_another_folder(self) -> None:
        elsewhere = self.arm("elsewhere/arm-b")
        result = run_tests(elsewhere, self.visible)
        record_result(self.ledger_now, elsewhere, "visible", result, self.task_dir)
        self.assertEqual(self.stale(), [])

    def test_a_packet_with_no_fingerprints_cannot_be_verified(self) -> None:
        packet = self.ledger_now["packet"]
        assert packet is not None
        del packet["fingerprints"]["arm-b"]
        self.assertEqual(
            self.stale(),
            [
                "arm-b went into the judging packet with no fingerprint, so what the judge saw "
                "cannot be verified - re-run pack"
            ],
        )

    def test_a_packet_from_version_1_2_0_is_checked_where_the_legs_ran(self) -> None:
        packet = self.ledger_now["packet"]
        assert packet is not None
        del packet["paths"]
        problem = "went into the judging packet and is not on disk now - re-run pack and record"
        self.assertEqual(self.stale(), [f"arm-b {problem}"])
        self.ledger_now["arms"]["arm-b"] = {"path": str(self.arm_b)}
        self.assertEqual(self.stale(), [])

    def test_a_packet_of_two_other_arms_says_nothing_about_this_one(self) -> None:
        packet = self.ledger_now["packet"]
        assert packet is not None
        packet["order"] = {"submission-1": "arm-b", "submission-2": "arm-c"}
        self.assertEqual(self.stale(), [])


class TestRefusals(EvidenceTest):
    def test_there_is_none_for_a_ledger_that_holds(self) -> None:
        self.assertEqual(refusals(self.ledger_now, self.arm_a, self.task), [])

    def test_a_card_that_record_would_not_file_now_is_refused(self) -> None:
        self.write("arm-b/solution.py", "")
        card = self.ledger_now["scorecard"]
        assert card is not None
        del card["task"]  # version 1.1.0 recorded none
        self.assertEqual(
            refusals(self.ledger_now, self.arm_a, self.task),
            [
                "arm-b changed after the judging packet was built - re-run pack and record",
                "the recorded scorecard fails a check record makes: Expected the scorecard to be "
                "titled `# Scorecard - t`, got `no title` - re-run record",
            ],
        )


if __name__ == "__main__":
    unittest.main()
