"""Walking, staging and fingerprinting the files of an arm."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

from helpers import RIGHT, WRONG, FolderTest

from eval_harness import META, arm_fingerprint, iter_files, stage
from eval_harness.files import iter_all_files, read_json


def names(paths: list[Path], root: Path) -> list[str]:
    return [path.relative_to(root).as_posix() for path in paths]


class TestWalk(FolderTest):
    def test_build_residue_is_not_part_of_an_arm(self) -> None:
        arm = self.arm()
        for residue in ("__pycache__/a.py", ".git/config", ".pytest_cache/x", ".DS_Store", "b.pyc"):
            self.write(f"arm-a/{residue}", "residue")
        self.assertEqual(names(list(iter_files(arm)), arm), [META, "solution.py"])
        self.assertEqual(len(list(iter_all_files(arm))), 7)

    def test_an_arm_below_a_folder_named_like_residue_still_holds_its_files(self) -> None:
        arm = self.arm(".git/checkout/__pycache__/arm-a")
        self.assertEqual(names(list(iter_files(arm)), arm), [META, "solution.py"])

    def test_a_linked_folder_is_walked_like_any_other(self) -> None:
        arm = self.arm()
        shared = self.write("shared/helper.py", "").parent
        (arm / "lib").symlink_to(shared, target_is_directory=True)
        self.assertIn("lib/helper.py", names(list(iter_files(arm)), arm))

    def test_a_link_back_to_a_folder_above_ends_the_walk_there(self) -> None:
        arm = self.arm()
        (arm / "sub").mkdir()
        (arm / "sub" / "loop").symlink_to(arm, target_is_directory=True)
        self.assertEqual(names(list(iter_files(arm)), arm), [META, "solution.py"])

    def test_a_link_to_nothing_is_not_a_file(self) -> None:
        arm = self.arm()
        (arm / "gone").symlink_to(self.root / "nowhere")
        self.assertEqual(names(list(iter_files(arm)), arm), [META, "solution.py"])

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_folder_that_cannot_be_read_is_an_error_and_not_an_empty_folder(self) -> None:
        locked = self.write("arm-a/locked/copy.py", "").parent
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o755)
        with self.assertRaises(PermissionError):
            list(iter_files(self.arm()))


class TestStage(FolderTest):
    def test_an_arm_is_staged_without_the_files_that_name_its_author(self) -> None:
        arm = self.arm()
        self.write("arm-a/data/meta.json", "{}")
        self.write("arm-a/data/words.txt", "a b")
        stage(arm, self.root / "staged")
        found = names(list(iter_files(self.root / "staged")), self.root / "staged")
        self.assertEqual(found, ["data/words.txt", "solution.py"])

    def test_a_folder_can_be_staged_whole(self) -> None:
        arm = self.arm()
        stage(arm, self.root / "staged", skip_meta=False)
        self.assertEqual(arm_fingerprint(self.root / "staged"), arm_fingerprint(arm))

    def test_a_script_stays_executable(self) -> None:
        self.write("arm-a/run.sh", "#!/bin/sh\n").chmod(0o755)
        stage(self.arm(), self.root / "staged")
        self.assertTrue(os.access(self.root / "staged" / "run.sh", os.X_OK))

    def test_a_staged_file_replaces_a_read_only_one(self) -> None:
        self.write("staged/solution.py", WRONG).chmod(0o444)
        stage(self.arm(), self.root / "staged")
        self.assertEqual((self.root / "staged" / "solution.py").read_text(), RIGHT)

    def test_a_folder_can_be_staged_into_itself_once(self) -> None:
        arm = self.arm()
        stage(arm, arm / "copy")
        self.assertEqual(
            names(list(iter_files(arm)), arm), ["copy/solution.py", META, "solution.py"]
        )


class TestFingerprint(FolderTest):
    def test_it_stays_the_same_until_a_file_changes(self) -> None:
        arm = self.arm()
        self.write("arm-a/extra/helper.py", "X = 1\n")
        before = arm_fingerprint(arm)

        self.write("arm-a/__pycache__/solution.pyc", "bytecode")
        os.utime(arm / "solution.py", (0, 0))
        self.assertEqual(arm_fingerprint(arm), before)

        for name in ("extra/helper.py", "solution.py", META):  # written in another order
            self.write(f"copy/{name}", (arm / name).read_bytes())
        self.assertEqual(arm_fingerprint(self.root / "copy"), before)

        self.write("arm-a/solution.py", WRONG)
        self.assertNotEqual(arm_fingerprint(arm), before)

    def test_it_moves_when_one_file_is_folded_into_the_next(self) -> None:
        arm = self.arm()
        before = arm_fingerprint(arm)
        carrier, folded = arm / META, arm / "solution.py"
        carrier.write_bytes(carrier.read_bytes() + b"\0solution.py\0" + folded.read_bytes())
        folded.unlink()
        self.assertNotEqual(arm_fingerprint(arm), before)

    def test_it_is_the_one_that_version_1_2_0_recorded(self) -> None:
        self.write("old/a/b.txt", "one\n")
        self.write("old/a-b.txt", b"\x00\xff")
        self.write("old/\u00e9 \u65e5.py", "")
        recorded = "cb803bc8f79c9779f847705eff2e77e5d92dd8fc485329067483975e7c9b61cb"
        self.assertEqual(arm_fingerprint(self.root / "old"), recorded)

    def test_a_file_name_that_is_not_utf8_can_be_hashed(self) -> None:
        arm = self.arm()
        before = arm_fingerprint(arm)
        try:
            (arm / os.fsdecode(b"\xff.py")).touch()
        except OSError:
            self.skipTest("this file system takes no such name")
        self.assertNotEqual(arm_fingerprint(arm), before)


class TestReadJson(FolderTest):
    def test_a_file_that_holds_no_json_is_named(self) -> None:
        for content in (b"{", b"", b'{"name": "\xe9"}', b"[" * 100_000):
            with self.subTest(content=content[:20]):
                path = self.write("data.json", content)
                with self.assertRaisesRegex(ValueError, "^Expected `.*data.json` to be valid JSON"):
                    read_json(path)

    def test_a_byte_order_mark_is_no_part_of_the_data(self) -> None:
        self.assertEqual(read_json(self.write("data.json", b"\xef\xbb\xbf[1]")), [1])


if __name__ == "__main__":
    unittest.main()
