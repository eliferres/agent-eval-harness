"""The judging packet and the shuffle behind it."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from helpers import RIGHT, WRONG, FolderTest

from eval_harness import (
    SCORECARD_TEMPLATE,
    Packet,
    arm_fingerprint,
    blind_order,
    build_packet,
    iter_files,
    load_task,
    stage,
)


class TestBlindOrder(unittest.TestCase):
    def test_a_seed_gives_one_order_whichever_arm_comes_first(self) -> None:
        for number in range(20):
            with self.subTest(number):
                order = blind_order(str(number), ["arm-a", "arm-b"])
                self.assertEqual(order, blind_order(str(number), ["arm-b", "arm-a"]))
                self.assertEqual(sorted(order), ["arm-a", "arm-b"])

    def test_the_order_depends_on_the_seed_and_on_the_arms(self) -> None:
        by_seed = {tuple(blind_order(str(n), ["arm-a", "arm-b"])) for n in range(20)}
        self.assertEqual(len(by_seed), 2)
        first = {blind_order("seed", ["a", f"b{n}"])[0] == "a" for n in range(20)}
        self.assertEqual(first, {True, False})

    def test_an_order_that_was_recorded_can_be_shuffled_again(self) -> None:
        self.assertEqual(blind_order("d3f1a6c20b7e4491", ["arm-a", "arm-b"]), ["arm-b", "arm-a"])


class TestBuildPacket(FolderTest):
    def pack(self, *arms: Path) -> Packet:
        return build_packet(load_task(self.task_dir), arms, self.runs)

    def files(self) -> list[str]:
        packet = self.runs / "t" / "packet"
        return [path.relative_to(packet).as_posix() for path in iter_files(packet)]

    def test_the_judge_gets_the_work_and_no_name(self) -> None:
        self.write("arm-a/data/meta.json", '{"arm": "arm-a"}')
        self.pack(self.arm("arm-a"), self.arm("arm-b", WRONG))
        self.assertEqual(
            self.files(),
            [
                "SPEC.md",
                "judge-brief.md",
                "scorecard.md",
                "submission-1/solution.py",
                "submission-2/solution.py",
            ],
        )
        for path in iter_files(self.runs / "t" / "packet"):
            self.assertNotIn("arm-", path.read_text(encoding="utf-8"))
        card = self.runs / "t" / "packet" / "scorecard.md"
        self.assertEqual(card.read_text(encoding="utf-8"), SCORECARD_TEMPLATE.format(task="t"))

    def test_the_key_says_which_arm_is_which_and_what_the_judge_was_given(self) -> None:
        arms = {"arm-a": self.arm("arm-a"), "arm-b": self.arm("arm-b", WRONG)}
        key = self.pack(*arms.values())
        packet = Path(key["packet"])
        self.assertEqual(packet, self.runs / "t" / "packet")
        self.assertEqual(key["seed"], "seed-1")
        for slot, source in zip(key["order"].values(), (packet / name for name in key["order"])):
            answer = RIGHT if slot == "arm-a" else WRONG
            self.assertEqual((source / "solution.py").read_text(encoding="utf-8"), answer)
        self.assertEqual(key["paths"], {name: str(path) for name, path in arms.items()})
        prints = {name: arm_fingerprint(path) for name, path in arms.items()}
        self.assertEqual(key["fingerprints"], prints)

    def test_the_key_describes_the_arms_as_they_were_before_the_copy(self) -> None:
        arms = [self.arm("arm-a"), self.arm("arm-b")]
        before = {path.name: arm_fingerprint(path) for path in arms}

        def stage_and_edit(source: Path, target: Path) -> None:
            stage(source, target)
            (source / "solution.py").write_text(WRONG, encoding="utf-8")

        with mock.patch("eval_harness.packet.stage", stage_and_edit):
            self.assertEqual(self.pack(*arms)["fingerprints"], before)

    def test_a_second_packet_replaces_the_first(self) -> None:
        self.write("arm-a/extra.py", "")
        self.pack(self.arm("arm-a"), self.arm("arm-b"))
        (self.root / "arm-a" / "extra.py").unlink()
        self.pack(self.arm("arm-a"), self.arm("arm-b"))
        self.assertEqual(len(self.files()), 5)

    def test_arms_that_share_a_name_are_refused(self) -> None:
        one, two = self.arm("arm-a"), self.arm("elsewhere/arm-a")
        for arms in ((one, two), (one, one), (one,), (one, two, self.arm("arm-b"))):
            expected = self.assertRaisesRegex(ValueError, "^Expected two differently named arms")
            with self.subTest(arms=len(arms)), expected:
                self.pack(*arms)

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_packet_that_cannot_be_finished_leaves_the_last_one_whole(self) -> None:
        self.pack(self.arm("arm-a"), self.arm("arm-b"))
        before = self.files()
        self.write("arm-c/new.py", "")
        for locked in (self.write("arm-b/zzz.txt", ""), self.task_dir / "judge-brief.md"):
            with self.subTest(locked.name):
                locked.chmod(0)
                with self.assertRaises(PermissionError):
                    self.pack(self.arm("arm-b"), self.arm("arm-c"))
                self.assertEqual(self.files(), before)
                locked.chmod(0o644)
        self.pack(self.arm("arm-b"), self.arm("arm-c"))
        self.assertEqual(len(self.files()), 7)
        self.assertFalse((self.runs / "t" / "packet.new").exists())


if __name__ == "__main__":
    unittest.main()
