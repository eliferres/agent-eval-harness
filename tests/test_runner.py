"""Running a test folder against an arm."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import unittest
from importlib.machinery import EXTENSION_SUFFIXES

from helpers import HIDDEN_TEST, RIGHT, WRONG, FolderTest, ends_soon, suite

from eval_harness import Result, arm_fingerprint, run_tests

SKIPPED = "import unittest\n\nraise unittest.SkipTest('needs something else')\n"


class RunnerTest(FolderTest):
    def run_arm(
        self, solution: str = RIGHT, test: str = HIDDEN_TEST, timeout: float = 60
    ) -> Result:
        self.write("task/hidden-tests/test_value.py", test)
        return run_tests(self.arm(solution=solution), self.hidden, timeout)


class TestOutcome(RunnerTest):
    def test_a_right_answer_passes_and_a_wrong_one_fails(self) -> None:
        right, wrong = self.run_arm(RIGHT), self.run_arm(WRONG)
        self.assertEqual((right["ok"], right["ran"]), (True, 1))
        self.assertEqual((wrong["ok"], wrong["ran"]), (False, 1))
        self.assertIn("AssertionError: 41 != 42", wrong["output"])

    def test_a_run_in_which_no_test_ran_is_no_pass(self) -> None:
        self.assertFalse(self.run_arm(test=SKIPPED)["ok"])
        (self.hidden / "test_value.py").rename(self.hidden / "value_checks.py")
        result = run_tests(self.arm(), self.hidden)
        self.assertEqual((result["ok"], result["ran"]), (False, 0))

    def test_a_count_that_the_arm_prints_is_not_believed(self) -> None:
        printed = "import sys\nfor stream in (sys.stdout, sys.stderr):\n"
        printed += "    print('Ran 99 tests in 0.1s', file=stream)\n"
        self.assertEqual(self.run_arm(printed + RIGHT)["ran"], 1)

    def test_an_arm_that_ends_the_process_early_ran_nothing(self) -> None:
        result = self.run_arm("import os\nprint('Ran 1 test', flush=True)\nos._exit(0)\n")
        self.assertEqual((result["ok"], result["ran"]), (False, 0))

    def test_a_pass_needs_the_tests_and_the_exit_status(self) -> None:
        for status, solution in ((0, WRONG), (3, RIGHT)):
            with self.subTest(status=status):
                leave = f"import atexit, os\natexit.register(os._exit, {status})\n"
                result = self.run_arm(leave + solution)
                self.assertEqual((result["ok"], result["ran"]), (False, 1))

    def test_an_arm_with_a_unittest_of_its_own_does_not_grade_itself(self) -> None:
        self.write("arm-a/unittest.py", "class TestCase: ...\n\n\ndef main(): ...\n")
        self.assertFalse(self.run_arm(WRONG)["ok"])

    def test_an_arms_module_is_hidden_only_by_what_unittest_loads(self) -> None:
        loaded = "import sys\nimport unittest\nprint(*sys.modules)\n"
        alone = subprocess.check_output([sys.executable, "-c", loaded], text=True).split()
        in_a_run = self.run_arm(test=loaded)["output"].splitlines()[0].split()
        self.assertEqual(set(in_a_run) - {*alone, "__future__"}, {"test_value"})

    def test_an_arm_that_hangs_is_killed_at_the_limit(self) -> None:
        result = self.run_arm("import time\n\ntime.sleep(60)\n", timeout=0.5)
        self.assertEqual((result["ok"], result["ran"], result["timed_out"]), (False, 0, True))
        expected = "the test run was killed after 0.5 seconds without finishing"
        self.assertEqual(result["output"], expected)

    def test_a_result_names_what_was_there_before_the_run(self) -> None:
        for path in (self.root / "arm-a" / "solution.py", self.hidden / "test_new.py"):
            with self.subTest(path.name):
                rewrite = f"from pathlib import Path\n\nPath({str(path)!r}).write_text('X = 1')\n"
                arm = self.arm(solution=rewrite + RIGHT)
                before = {
                    "fingerprint": arm_fingerprint(arm),
                    "tests_fingerprint": arm_fingerprint(self.hidden),
                }
                result = run_tests(arm, self.hidden)
                self.assertEqual({name: result.get(name) for name in before}, before)
                self.assertEqual(path.read_text(), "X = 1")


class TestProcess(RunnerTest):
    """What an arm's code can see, and what it can leave behind."""

    def test_what_the_arm_started_ends_with_the_run(self) -> None:
        for name, last_line in (("ends", "\n"), ("hangs", "import time\ntime.sleep(60)\n")):
            with self.subTest(name):
                pid = self.root / name
                start = (
                    "import subprocess\nfrom pathlib import Path\n\n"
                    "sleeper = subprocess.Popen(['sleep', '60'])\n"
                    f"Path({str(pid)!r}).write_text(str(sleeper.pid))\n"
                )
                began = time.monotonic()
                result = self.run_arm(start + RIGHT + last_line, timeout=3)
                self.assertLess(time.monotonic() - began, 20)
                self.assertEqual(result["ok"], name == "ends")
                self.assertTrue(ends_soon(int(pid.read_text())))

    def test_it_is_not_told_where_the_harness_was_started(self) -> None:
        self.addCleanup(os.environ.pop, "OLDPWD", None)
        os.environ["OLDPWD"] = str(self.task_dir)
        look = suite(
            "self.assertNotIn('PWD', os.environ)",
            "self.assertNotIn('OLDPWD', os.environ)",
            f"self.assertFalse(os.path.samefile('.', {os.getcwd()!r}))",
            "self.assertEqual(sys.argv[1:], [])",
        )
        result = self.run_arm(test=look)
        self.assertTrue(result["ok"], result["output"])

    def test_a_bare_assert_counts_whatever_the_environment_says(self) -> None:
        self.addCleanup(os.environ.pop, "PYTHONOPTIMIZE", None)
        os.environ["PYTHONOPTIMIZE"] = "1"
        self.assertFalse(self.run_arm(WRONG, suite("assert answer() == 42"))["ok"])

    def test_it_has_nothing_on_standard_input(self) -> None:
        result = self.run_arm(test=suite("self.assertEqual(sys.stdin.read(), '')"))
        self.assertTrue(result["ok"], result["output"])

    def test_the_folder_it_runs_in_is_its_own(self) -> None:
        use = "import atexit, os, shutil\n\nos.mkdir('report')\n"
        use += "atexit.register(lambda: [shutil.rmtree(name) for name in os.listdir('.')])\n"
        result = self.run_arm(use + RIGHT)
        self.assertEqual((result["ok"], result["ran"]), (True, 1), result["output"])

    def test_nothing_it_writes_reaches_the_arm_or_the_tests(self) -> None:
        write = "from pathlib import Path\n\nPath(__file__).with_name('new.txt').write_text('')\n"
        self.assertTrue(self.run_arm(write + RIGHT)["ok"])
        self.assertEqual(list(self.root.rglob("new.txt")), [])


class TestStaging(RunnerTest):
    """What the tests find beside them."""

    def test_the_arms_own_metadata_is_left_out_and_a_data_file_is_kept(self) -> None:
        self.write("arm-a/data/meta.json", "{}")
        look = suite(
            "here = os.path.dirname(__file__)",
            "self.assertFalse(os.path.exists(os.path.join(here, 'meta.json')))",
            "self.assertTrue(os.path.exists(os.path.join(here, 'data', 'meta.json')))",
        )
        result = self.run_arm(test=look)
        self.assertTrue(result["ok"], result["output"])

    def test_a_test_fixture_may_have_any_name(self) -> None:
        self.write("task/hidden-tests/meta.json", "{}")
        look = suite("self.assertTrue(os.path.exists(os.path.join(sys.path[0], 'meta.json')))")
        result = self.run_arm(test=look)
        self.assertTrue(result["ok"], result["output"])

    def test_a_file_of_the_tests_replaces_the_arms_file_of_that_name(self) -> None:
        self.write("arm-a/test_value.py", "raise SystemExit('the wrong file')\n").chmod(0o444)
        self.assertTrue(self.run_arm()["ok"])

    def test_a_module_of_the_tests_replaces_the_arms_module_of_that_name(self) -> None:
        self.write("task/hidden-tests/utils.py", "WANTED = 42\n")
        self.write("arm-a/utils/__init__.py", "WANTED = 41\n")
        self.write("arm-a/utils/words.txt", "")
        self.write(f"arm-a/utils{EXTENSION_SUFFIXES[-1]}", "no real one")
        look = suite(
            "from utils import WANTED",
            "self.assertEqual(answer(), WANTED)",
            "self.assertTrue(os.path.exists(os.path.join(sys.path[0], 'utils', 'words.txt')))",
        )
        for solution in (RIGHT, WRONG):
            result = self.run_arm(solution, look)
            self.assertEqual(result["ok"], solution == RIGHT, result["output"])

    def test_a_package_or_a_module_of_the_tests_takes_the_place_of_a_link(self) -> None:
        self.write("arm-a/lib/__init__.py", RIGHT)
        (self.root / "arm-a" / "helpers").symlink_to("lib", target_is_directory=True)
        look = suite("from helpers import WANTED", "self.assertEqual(answer(), WANTED)")
        for name in ("helpers.py", "helpers/__init__.py"):
            with self.subTest(name):
                self.write(f"task/hidden-tests/{name}", "WANTED = 42\n")
                result = self.run_arm("from lib import answer\n", look)
                self.assertTrue(result["ok"], result["output"])

    def test_the_arm_may_have_kept_the_tests_with_a_link_among_them(self) -> None:
        self.write("task/hidden-tests/one/number.txt", "42")
        (self.hidden / "now").symlink_to("one", target_is_directory=True)
        shutil.copytree(self.hidden, self.root / "arm-a", symlinks=True)
        read = suite(
            "with open(os.path.join(sys.path[0], 'now', 'number.txt')) as file:",
            "    self.assertEqual(answer(), int(file.read()))",
        )
        result = self.run_arm(test=read)
        self.assertTrue(result["ok"], result["output"])

    def test_the_arm_can_import_through_a_link_of_its_own(self) -> None:
        self.write("arm-a/src/inner.py", RIGHT)
        (self.root / "arm-a" / "lib").symlink_to("src", target_is_directory=True)
        result = self.run_arm("from lib.inner import answer\n")
        self.assertTrue(result["ok"], result["output"])

    def test_the_tests_can_start_a_script_of_the_arm(self) -> None:
        self.write("arm-a/run.sh", "#!/bin/sh\nexit 0\n").chmod(0o755)
        self.write("arm-a/main.py", "import solution\n")
        start = suite(
            "here = os.path.dirname(__file__)",
            "subprocess.run([os.path.join(here, 'run.sh')], check=True)",
            "subprocess.run([sys.executable, os.path.join(here, 'main.py')], check=True)",
        )
        result = self.run_arm(test=start)
        self.assertTrue(result["ok"], result["output"])


class TestLog(RunnerTest):
    def test_the_last_25_lines_are_kept_however_much_an_arm_prints(self) -> None:
        flood = "for number in range(300_000):\n    print('line', number)\n"
        output = self.run_arm(flood + RIGHT, suite("self.fail('at the end')"))["output"]
        self.assertEqual(len(output.splitlines()), 25)
        self.assertIn("line 299999", output)
        self.assertTrue(output.endswith("FAILED (failures=1)"), output)

    def test_bytes_that_are_not_utf8_are_replaced(self) -> None:
        raw = "import sys\n\nsys.stdout.buffer.write(b'caf\\xe9')\n"
        result = self.run_arm(raw + RIGHT)
        self.assertTrue(result["ok"])
        self.assertTrue(result["output"].startswith("caf\ufffd\n"), result["output"])

    def test_it_holds_no_colour_codes_when_colour_is_forced(self) -> None:
        self.addCleanup(os.environ.pop, "FORCE_COLOR", None)
        os.environ["FORCE_COLOR"] = "1"
        self.assertNotIn("\x1b", self.run_arm(WRONG)["output"])

    def test_the_time_is_recorded_in_utc(self) -> None:
        self.assertRegex(self.run_arm()["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")


if __name__ == "__main__":
    unittest.main()
