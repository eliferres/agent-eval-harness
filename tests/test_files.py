"""Walking, staging and fingerprinting the files of an arm."""

from __future__ import annotations

import os
import unittest
from collections.abc import Mapping
from pathlib import Path

from helpers import RIGHT, WRONG, FolderTest

from eval_harness import META, arm_fingerprint, iter_files, replaced, stage
from eval_harness.files import accepted_fingerprints, iter_all_files, make_way, read_json


def names(paths: list[Path], root: Path) -> list[str]:
    return [path.relative_to(root).as_posix() for path in paths]


def fill(folder: Path, content: Mapping[str, str | Path]) -> Path:
    """Make a folder with these files; a Path as content makes a link to that folder."""
    folder.mkdir(parents=True)
    for name, held in content.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(held, Path):
            path.symlink_to(held, target_is_directory=True)
        else:
            path.write_text(held, encoding="utf-8")
    return folder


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

    def test_a_file_behind_a_link_is_listed_once_and_where_it_lies(self) -> None:
        arm = self.arm()
        (arm / "loop").symlink_to(arm, target_is_directory=True)
        for number in range(10):
            self.write(f"arm-a/{number}/x", "")
            for name in ("one", "two"):
                link = arm / str(number) / name
                link.symlink_to(f"../{(number + 1) % 10}", target_is_directory=True)
        expected = [*(f"{number}/x" for number in range(10)), META, "solution.py"]
        self.assertEqual(names(list(iter_files(arm)), arm), expected)

    def test_a_link_to_a_folder_outside_is_refused(self) -> None:
        arm, link = self.arm(), self.root / "arm-a" / "both"
        for target in (self.root, self.arm("arm-b"), self.arm("arm-a-2")):
            link.symlink_to(target, target_is_directory=True)
            message = f"^Expected `{link}` to lead to a folder inside `{arm}`, got `{target}` - "
            for files in (iter_files, iter_all_files):
                with self.assertRaisesRegex(ValueError, message):
                    list(files(arm))
            link.unlink()

    def test_a_link_to_a_file_outside_is_a_file(self) -> None:
        """A virtual environment holds one: its interpreter."""
        arm = self.arm()
        (arm / "python").symlink_to(self.write("bin/python", ""))
        self.assertEqual(names(list(iter_files(arm)), arm), [META, "python", "solution.py"])

    def test_a_link_into_a_folder_that_cannot_be_read_is_an_error(self) -> None:
        arm, locked = self.arm(), self.write("locked/inner/x", "").parents[1]
        (arm / "lib").symlink_to(locked / "inner", target_is_directory=True)
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o755)
        with self.assertRaises(PermissionError):
            list(iter_files(arm))

    def test_a_link_that_leads_nowhere_is_not_a_file(self) -> None:
        arm = self.arm()
        (arm / "gone").symlink_to(self.root / "nowhere")
        (arm / "itself").symlink_to("itself")
        (arm / "through-a-file").symlink_to("solution.py/x")
        (arm / "no-name").symlink_to("x" * 300)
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

    def test_a_link_leads_to_the_staged_folder(self) -> None:
        arm = self.arm()
        self.write("arm-a/src/deep/inner.py", "")
        (arm / "lib").symlink_to(arm / "src", target_is_directory=True)
        (arm / "src" / "deep" / "up").symlink_to("../..", target_is_directory=True)
        alias = self.root / "alias"
        alias.symlink_to(arm, target_is_directory=True)
        for name, source in (("staged", arm), ("staged-by-alias", alias)):
            stage(source, self.root / name)
            self.assertEqual(os.readlink(self.root / name / "lib"), "src")
            self.assertEqual(os.readlink(self.root / name / "src" / "deep" / "up"), "../..")

    def test_a_staged_file_replaces_a_read_only_one(self) -> None:
        self.write("staged/solution.py", WRONG).chmod(0o444)
        stage(self.arm(), self.root / "staged")
        self.assertEqual((self.root / "staged" / "solution.py").read_text(), RIGHT)

    def test_a_folder_can_be_staged_over_a_copy_of_itself(self) -> None:
        arm = self.arm()
        self.write("arm-a/data/words.txt", "a b")
        (arm / "now").symlink_to("data", target_is_directory=True)
        for _ in range(2):
            stage(arm, self.root / "staged", skip_meta=False)
        self.assertEqual(arm_fingerprint(self.root / "staged"), arm_fingerprint(arm))

    def test_a_folder_can_be_staged_into_itself_once(self) -> None:
        arm = self.arm()
        stage(arm, arm / "copy")
        self.assertEqual(
            names(list(iter_files(arm)), arm), ["copy/solution.py", META, "solution.py"]
        )


class TestReplaced(FolderTest):
    def test_a_test_file_is_listed_when_it_takes_the_place_of_other_work(self) -> None:
        for own, test, listed in (
            ("solution.py", "solution.py", True),
            ("solution.py", "solution/__init__.py", True),
            ("utils/__init__.py", "utils.py", True),
            ("deep/utils/__init__.py", "deep/utils.py", True),
            ("cases.json", "cases.json", True),
            ("__init__.py", "__init__.py", True),
            ("utils/words.txt", "utils.py", False),
            ("cases/__init__.py", "cases.json", False),
            ("deep/utils.py", "utils.py", False),
        ):
            with self.subTest(own=own, test=test):
                arm = self.write(f"{own}-{test}/arm/{own}", "own").parents[own.count("/")]
                tests = self.write(f"{own}-{test}/tests/{test}", "test").parents[test.count("/")]
                self.assertEqual(replaced(arm, tests), [test] if listed else [])
                (tests / test).write_text("own")
                self.assertEqual(replaced(arm, tests), [])

    def test_a_test_file_that_replaces_two_files_is_listed_once(self) -> None:
        for path in ("arm/utils.py", "arm/utils/__init__.py", "tests/utils.py"):
            self.write(path, path)
        self.assertEqual(replaced(self.root / "arm", self.root / "tests"), ["utils.py"])


class TestClash(FolderTest):
    """A name that is a file, a folder or a link to a folder, on either side."""

    def test_the_tests_take_the_place_of_whatever_the_arm_has_there(self) -> None:
        lib = Path("lib")
        cases: list[tuple[dict[str, str | Path], dict[str, str | Path], list[str], list[str]]] = [
            ({"data/x": "own"}, {"data": "test"}, ["data"], []),
            ({"data": "own"}, {"data/x": "test"}, ["data"], []),
            ({"data": lib, "lib/x": "own"}, {"data": "test"}, ["data"], ["lib/x"]),
            ({"data": lib, "lib/x": "own"}, {"data/x": "own"}, ["data"], ["lib/x"]),
            ({"data": "own"}, {"data": lib, "lib/x": "own"}, ["data"], []),
            ({"data/x": "own"}, {"data": lib, "lib/x": "own"}, ["data"], []),
            ({"data": Path("other"), "other/x": ""}, {"data": lib}, ["data"], ["other/x"]),
            ({"data": lib, "lib/x": "own"}, {"data": lib}, [], ["lib/x"]),
            ({"data/x": "own"}, {"data/y": "test"}, [], ["data/x"]),
        ]
        for number, (own, test, listed, left) in enumerate(cases):
            with self.subTest(own=own, test=test):
                arm = fill(self.root / str(number) / "arm", own)
                tests = fill(self.root / str(number) / "tests", test)
                (tests / "lib").mkdir(exist_ok=True)
                self.assertEqual(replaced(arm, tests), listed)
                make_way(arm, tests)
                self.assertEqual(names(list(iter_files(arm)), arm), left)
                stage(tests, arm)
                for name in names(list(iter_files(tests)), tests):
                    self.assertEqual((arm / name).read_bytes(), (tests / name).read_bytes())

    def test_a_link_to_a_package_goes_and_the_package_stays(self) -> None:
        arm = fill(self.root / "arm", {"lib/__init__.py": "own", "utils": Path("lib")})
        tests = fill(self.root / "tests", {"utils.py": "test"})
        self.assertEqual(replaced(arm, tests), ["utils.py"])
        make_way(arm, tests)
        self.assertEqual(sorted(path.name for path in arm.iterdir()), ["lib"])
        self.assertEqual(names(list(iter_files(arm)), arm), ["lib/__init__.py"])

    def test_a_link_goes_when_the_tests_make_a_package_of_what_lies_behind_it(self) -> None:
        arm = fill(self.root / "arm", {"lib/words.txt": "own", "utils": Path("lib")})
        tests = fill(self.root / "tests", {"lib/__init__.py": "", "utils.py": "test"})
        self.assertEqual(replaced(arm, tests), ["utils.py"])
        make_way(arm, tests)
        self.assertFalse((arm / "utils").exists())


class TestMakeWay(FolderTest):
    def test_a_link_goes_and_what_lies_behind_it_stays(self) -> None:
        arm = self.write("arm/lib/deep/kept.py", "own").parents[2]
        (arm / "helpers").symlink_to("lib", target_is_directory=True)
        (arm / "lib" / "inner").symlink_to("deep", target_is_directory=True)
        tests = self.write("tests/helpers/inner/kept.py", "test").parents[2]
        make_way(arm, tests)
        self.assertFalse((arm / "helpers").is_symlink())
        self.assertEqual((arm / "lib" / "inner" / "kept.py").read_text(), "own")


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

    def test_it_moves_with_the_executable_bit_and_with_a_link(self) -> None:
        arm = self.arm()
        seen = {arm_fingerprint(arm)}
        (arm / "solution.py").chmod(0o755)
        seen.add(arm_fingerprint(arm))
        for folder in ("one", "two"):
            (arm / folder).mkdir()
            (arm / "lib").unlink(missing_ok=True)
            (arm / "lib").symlink_to(folder, target_is_directory=True)
            seen.add(arm_fingerprint(arm))
        self.assertEqual(len(seen), 4)

    def test_it_moves_when_one_file_is_folded_into_the_next(self) -> None:
        arm = self.arm()
        before = arm_fingerprint(arm)
        carrier, folded = arm / META, arm / "solution.py"
        carrier.write_bytes(carrier.read_bytes() + b"\0solution.py\0" + folded.read_bytes())
        folded.unlink()
        self.assertNotEqual(arm_fingerprint(arm), before)

    def test_the_one_that_version_1_2_0_recorded_is_accepted(self) -> None:
        self.write("old/a/b.txt", "one\n")
        self.write("old/a-b.txt", b"\x00\xff")
        self.write("old/\u00e9 \u65e5.py", "")
        recorded = "cb803bc8f79c9779f847705eff2e77e5d92dd8fc485329067483975e7c9b61cb"
        self.assertIn(recorded, accepted_fingerprints(self.root / "old"))
        (self.root / "old" / "a-b.txt").chmod(0o755)
        (self.root / "old" / "link").symlink_to("a", target_is_directory=True)
        self.assertIn(recorded, accepted_fingerprints(self.root / "old"))

    def test_no_folder_has_the_one_that_another_had_in_version_1_2_0(self) -> None:
        """Without the marker, the kind of each file on the left reads as a name on the right."""
        today = fill(self.root / "today", {"app": "code", "limits": "zz"})
        content = {"app": "code", "file": "limits", "zz": "file"}
        crafted = fill(self.root / "crafted", content)
        self.assertNotIn(arm_fingerprint(today), accepted_fingerprints(crafted))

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
