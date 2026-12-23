"""The commands, from the arguments to the exit code."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import (
    CARD,
    HIDDEN_TEST,
    RIGHT,
    ROOT,
    VISIBLE_TEST,
    WRONG,
    Done,
    FolderTest,
    ends_soon,
    eval_cli,
)

import eval_harness as harness
from eval_harness import Result


class CommandTest(FolderTest):
    """A test with a right arm-a and a wrong arm-b beside the task."""

    def setUp(self) -> None:
        super().setUp()
        self.arm_a, self.arm_b = self.arm("arm-a"), self.arm("arm-b", WRONG)

    def run_cli(self, command: str, *args: object) -> Done:
        return eval_cli("--runs", self.runs, command, self.task_dir, *args)

    def file_card(self, card: str = CARD) -> Done:
        return self.run_cli("record", self.write("card.md", card))

    def take_to_ship(self) -> None:
        """Run every step for arm-a, and have the judge pick it."""
        for command, *arms in (
            ("check", self.arm_a),
            ("grade", self.arm_a),
            ("pack", self.arm_a, self.arm_b),
        ):
            done = self.run_cli(command, *arms)
            self.assertEqual(done.status, 0, done)
        order = self.ledger()["packet"]["order"]
        picked = CARD if order["submission-2"] == "arm-a" else swapped(CARD)
        self.assertEqual(self.file_card(picked).status, 0)

    def assert_error(self, done: Done, message: str) -> None:
        """One line on standard error, nothing on standard output, and exit code 2."""
        self.assertEqual((done.status, done.out), (2, ""))
        self.assertEqual(len(done.err.splitlines()), 1, done.err)
        self.assertIn(message, done.err)


def swapped(card: str) -> str:
    """A scorecard with the two submissions changed over."""
    return card.replace("-1", "-?").replace("-2", "-1").replace("-?", "-2")


class TestCheckAndGrade(CommandTest):
    def test_a_passing_arm_is_green_and_exits_0(self) -> None:
        for command, line in (
            ("check", "check: arm-a visible tests PASS (1 ran)"),
            ("grade", "grade: arm-a hidden tests PASS (1 ran, blindness verified)"),
        ):
            with self.subTest(command):
                done = self.run_cli(command, self.arm_a)
                self.assertEqual((done.status, done.err), (0, ""))
                self.assertEqual(done.out.splitlines()[-1], line)
        self.assertEqual(
            sorted(self.ledger()["arms"]["arm-a"]), ["blindness", "hidden", "path", "visible"]
        )

    def test_a_failing_arm_exits_1_and_its_log_is_shown_and_filed(self) -> None:
        done = self.run_cli("grade", self.arm_b)
        self.assertEqual(done.status, 1)
        self.assertIn("AssertionError: 41 != 42", done.out)
        last_line = "grade: arm-b hidden tests FAIL (1 ran, blindness verified)\n"
        filed = self.ledger()["arms"]["arm-b"]["hidden"]
        self.assertEqual(done.out, f"{filed['output']}\n{last_line}")
        self.assertFalse(filed["ok"])

    def test_an_arm_that_holds_a_hidden_test_is_refused_and_not_run(self) -> None:
        self.assertEqual(self.run_cli("grade", self.arm_a).status, 0)
        self.write("arm-a/borrowed.py", HIDDEN_TEST)
        done = self.run_cli("grade", self.arm_a)
        self.assertEqual(done.status, 1)
        self.assertEqual(
            done.out,
            "grade: borrowed.py matches hidden test test_value.py\n"
            "grade: REFUSED - arm-a holds a copy of the hidden tests\n",
        )
        arm = self.ledger()["arms"]["arm-a"]
        self.assertFalse(arm["blindness"]["clean"])
        self.assertNotIn("hidden", arm)

    def test_a_hidden_test_file_that_will_not_run_is_warned_about(self) -> None:
        (self.hidden / "test_value.py").rename(self.hidden / "value_test.py")
        self.write("task/hidden-tests/test_shape.py", VISIBLE_TEST)
        done = self.run_cli("grade", self.arm_b)
        self.assertEqual(done.status, 0)
        self.assertIn("hidden tests PASS (1 ran, blindness verified)\n", done.out)
        self.assertEqual(
            done.err,
            "grade: warning: hidden test file `value_test.py` will not run: test discovery reads "
            "only files named test*.py, in folders holding an __init__.py\n",
        )

    def test_a_reference_solution_among_the_hidden_tests_is_warned_about(self) -> None:
        self.write("task/hidden-tests/solution.py", RIGHT)
        self.assertEqual(self.run_cli("grade", self.arm_a).status, 1)  # it is a copy, so a leak
        done = self.run_cli("grade", self.arm_b)
        self.assertEqual(
            (done.status, done.err),
            (
                0,
                "grade: warning: `solution.py` from the hidden tests is graded in place of the "
                "arm's own\n",
            ),
        )

    def test_an_arm_is_filed_under_the_name_of_its_folder(self) -> None:
        self.addCleanup(os.chdir, Path.cwd())
        for folder, arm in ((self.arm_a, "."), (self.arm("arm-c/sub"), "..")):
            os.chdir(folder)
            self.run_cli("check", arm)
        self.assertEqual(sorted(self.ledger()["arms"]), ["arm-a", "arm-c"])

    def test_an_arm_may_have_a_ledger_that_is_its_own_work(self) -> None:
        for number, content in enumerate(('{"arms": 2}', "[1, 2]", "no JSON")):
            self.write(f"arm-a/runs/{number}/ledger.json", content)
        self.assertEqual(self.run_cli("check", self.arm_a).status, 0)

    def test_an_arm_that_rewrites_the_tests_gets_no_result(self) -> None:
        target = self.hidden / "test_value.py"
        self.arm(solution=f"open({str(target)!r}, 'w').close()\n{RIGHT}")
        self.assert_error(self.run_cli("grade", self.arm_a), "rewritten while the arm ran")
        self.assertFalse(harness.ledger_path(self.runs, "t").exists())

    def test_a_task_can_be_run_by_another_runner(self) -> None:
        def other_runner(arm_dir: Path, _tests_dir: Path) -> Result:
            return {"ok": True, "ran": 7, "output": f"ran {arm_dir.name} elsewhere"}

        self.addCleanup(setattr, harness, "run_tests", harness.run_tests)
        harness.run_tests = other_runner  # type: ignore[assignment]  # it takes no time limit
        done = self.run_cli("check", self.arm_a)
        self.assertEqual(done.out, "ran arm-a elsewhere\ncheck: arm-a visible tests PASS (7 ran)\n")
        self.assertIn("fingerprint", self.ledger()["arms"]["arm-a"]["visible"])

    def test_a_result_of_another_runner_rests_on_the_files_from_before_the_run(self) -> None:
        def rewriting_runner(arm_dir: Path, _tests_dir: Path) -> Result:
            (arm_dir / "solution.py").write_text(WRONG)
            return {"ok": True, "ran": 1, "output": ""}

        self.addCleanup(setattr, harness, "run_tests", harness.run_tests)
        harness.run_tests = rewriting_runner  # type: ignore[assignment]  # it takes no time limit
        before = harness.arm_fingerprint(self.arm_a)
        self.run_cli("check", self.arm_a)
        self.assertEqual(self.ledger()["arms"]["arm-a"]["visible"]["fingerprint"], before)


class TestPackAndRecord(CommandTest):
    def test_the_packet_is_built_and_its_key_filed(self) -> None:
        done = self.run_cli("pack", self.arm_a, self.arm_b)
        packet, key = self.runs / "t" / "packet", self.runs / "t" / "ledger.json"
        self.assertEqual(
            done,
            (
                0,
                f"pack: {packet}\npack: give the judge that directory and nothing above it; "
                f"the unblinding key is in {key}\n",
                "",
            ),
        )
        self.assertEqual(sorted(self.ledger()["packet"]["order"].values()), ["arm-a", "arm-b"])
        self.assertEqual(self.ledger()["arms"], {})

    def test_the_packet_stays_the_one_whose_key_is_filed(self) -> None:
        self.run_cli("pack", self.arm_a, self.arm_b)
        self.rewrite_ledger([])
        new = [self.arm(name, f"X = 1\n{RIGHT}") for name in ("arm-c", "arm-d")]
        self.assert_error(self.run_cli("pack", *new), "to be a ledger")
        for solution in (self.runs / "t" / "packet").rglob("solution.py"):
            self.assertNotIn("X = 1", solution.read_text())

    def test_a_stop_while_the_packet_is_replaced_leaves_no_key_to_it(self) -> None:
        self.take_to_ship()
        stopped = mock.patch("shutil.rmtree", side_effect=KeyboardInterrupt)
        with stopped, self.assertRaises(KeyboardInterrupt):
            self.run_cli("pack", self.arm_a, self.arm_b)
        self.assertEqual((self.ledger()["packet"], self.ledger()["scorecard"]), (None, None))
        self.assertEqual(self.run_cli("pack", self.arm_a, self.arm_b).status, 0)

    def test_a_card_is_filed_and_unblinded(self) -> None:
        self.run_cli("pack", self.arm_a, self.arm_b)
        order = self.ledger()["packet"]["order"]
        notes = f"Graft notes: {'x' * 70}"
        done = self.file_card("\ufeff" + CARD.replace("Graft notes: nothing", notes))
        self.assertEqual(
            done.out.splitlines(),
            [
                f"record: submission-1 = {order['submission-1']}, score 4/10",
                f"record: submission-2 = {order['submission-2']}, score 9/10",
                f"record: winner submission-2 unblinds to {order['submission-2']}",
                f"record: graft reviewed yes - {'x' * 61}...",
            ],
        )
        self.assertEqual(done.status, 0)
        self.assertEqual(self.ledger()["scorecard"]["graft_notes"], "x" * 70)

    def test_a_loser_nobody_read_is_pointed_out(self) -> None:
        self.run_cli("pack", self.arm_a, self.arm_b)
        done = self.file_card(CARD.replace("reviewed: yes", "reviewed: no"))
        self.assertIn("record: graft reviewed NO - nothing\n", done.out)

    def test_a_card_that_does_not_fill_the_template_is_not_filed(self) -> None:
        self.run_cli("pack", self.arm_a, self.arm_b)
        self.assert_error(self.file_card(CARD.replace("Score: 9", "Score: 3")), "scored no lower")
        self.assertIsNone(self.ledger()["scorecard"])

    def test_a_card_needs_a_packet(self) -> None:
        self.assert_error(self.file_card(), "record: no packet for t - run pack first")

    def test_a_new_packet_takes_the_old_card_out_of_the_ledger(self) -> None:
        self.take_to_ship()
        self.run_cli("pack", self.arm_a, self.arm_b)
        self.assertIsNone(self.ledger()["scorecard"])


class TestShip(CommandTest):
    def test_four_green_legs_ship(self) -> None:
        self.take_to_ship()
        slot = {arm: slot for slot, arm in self.ledger()["packet"]["order"].items()}["arm-a"]
        self.assertEqual(
            self.run_cli("ship", self.arm_a),
            (
                0,
                "ship: t / arm-a\n"
                "  [green] visible tests  1 passed\n"
                "  [green] hidden tests   1 passed, blindness verified\n"
                f"  [green] blind judge    picked as {slot}, score 9/10 (floor 8)\n"
                "  [green] graft review   recorded: nothing\n"
                "SHIP\n",
                "",
            ),
        )

    def test_one_red_leg_does_not(self) -> None:
        self.take_to_ship()
        for command in ("check", "grade"):
            self.run_cli(command, self.arm_b)
        done = self.run_cli("ship", self.arm_b)
        self.assertEqual(done.status, 1)
        self.assertIn("  [ RED ] hidden tests   failing\n", done.out)
        self.assertTrue(done.out.endswith("NO SHIP - 2 of 4 legs green\n"), done.out)

    def test_the_floor_can_be_overridden(self) -> None:
        self.take_to_ship()
        self.run_cli("check", self.arm_b)
        self.assertIn("(floor 8)", self.run_cli("ship", self.arm_b).out)
        done = self.run_cli("ship", self.arm_b, "--floor", "0")
        self.assertRegex(done.out, r"\[green\] blind judge    not picked .*\(floor 0\)")

    def test_an_arm_that_changed_is_refused_without_a_verdict(self) -> None:
        self.take_to_ship()
        self.write("arm-a/solution.py", WRONG)
        done = self.run_cli("ship", self.arm_a)
        self.assertEqual(done.status, 1)
        lines = done.out.splitlines()
        self.assertEqual((lines[0], len(lines)), ("ship: t / arm-a", 5))
        for line in lines[1:]:
            self.assertRegex(line, "^ship: REFUSED - arm-a changed after ")

    def test_nothing_recorded_is_no_ship(self) -> None:
        done = self.run_cli("ship", self.arm_a)
        self.assertEqual((done.status, done.err), (1, ""))
        self.assertTrue(done.out.endswith("NO SHIP - 0 of 4 legs green\n"), done.out)


class TestInit(FolderTest):
    def test_a_new_task_is_named_after_its_folder_unless_told_otherwise(self) -> None:
        folder = self.root / "new"
        done = eval_cli("init", folder)
        hint = "fill SPEC.md and the two test dirs before running an arm"
        self.assertEqual(done, (0, f"init: scaffolded {folder} ({hint})\n", ""))
        self.assertEqual(harness.load_task(folder)["name"], "new")
        self.assertEqual(harness.load_task(folder)["judge_floor"], 8)
        eval_cli("init", self.root / "other", "--name", "a b", "--floor", "6")
        task = harness.load_task(self.root / "other")
        self.assertEqual((task["name"], task["judge_floor"]), ("a b", 6))

    def test_a_folder_that_exists_is_not_scaffolded(self) -> None:
        done = eval_cli("init", self.task_dir)
        self.assertEqual(done, (2, "", f"init: {self.task_dir} already exists\n"))


class TestBadInput(CommandTest):
    """Exit 2, with one line on standard error: 1 stands for a red verdict."""

    def test_an_arm_that_is_not_a_folder(self) -> None:
        typo = self.root / "arm-z"
        for command, *arms in (("check",), ("grade",), ("ship",), ("pack", self.arm_a)):
            with self.subTest(command):
                done = self.run_cli(command, *arms, typo)
                self.assert_error(done, f"{command}: Expected `{typo}` to be an arm directory")
        self.assertFalse(self.runs.exists())

    def test_a_runs_folder_inside_an_arm(self) -> None:
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.arm_a)
        before = sorted(self.arm_a.iterdir())
        for options, where in (((), self.arm_a / "runs"), (("--runs", "."), self.arm_a)):
            for command, *other in (("check",), ("grade",), ("pack", "../arm-b"), ("ship",)):
                with self.subTest(command, where=where.name):
                    done = eval_cli(*options, command, self.task_dir, ".", *other)
                    message = f"Expected no runs folder in the arm `.`, got `{where}` - "
                    self.assert_error(done, message)
        self.assertEqual(sorted(self.arm_a.iterdir()), before)

    def test_a_ledger_that_an_earlier_run_left_in_an_arm(self) -> None:
        for place in ("runs/t", "src/runs/t", "src/results/t"):
            ledger = self.write(f"arm-a/{place}/ledger.json", '{"task": "t", "arms": {}}')
            message = f"runs folder in the arm `{self.arm_a}`, got `{ledger}` - "
            for command, *other in (("check",), ("grade",), ("pack", self.arm_b), ("ship",)):
                with self.subTest(command, place=place):
                    self.assert_error(self.run_cli(command, self.arm_a, *other), message)
            ledger.unlink()
        self.assertFalse(self.runs.exists())

    def test_a_ledger_in_an_arm_that_was_cut_short_still_names_the_arms(self) -> None:
        self.write("arm-a/runs/t/ledger.json", '{\n  "arms": {\n    "arm-a"')
        done = self.run_cli("pack", self.arm_a, self.arm_b)
        self.assert_error(done, f"Expected no runs folder in the arm `{self.arm_a}`, got `")

    def test_a_link_out_of_an_arm(self) -> None:
        (self.arm_a / "both").symlink_to("..", target_is_directory=True)
        for command, *other in (("check",), ("grade",), ("pack", self.arm_b)):
            with self.subTest(command):
                done = self.run_cli(command, self.arm_a, *other)
                self.assert_error(done, "both` to lead to a folder inside `")
        self.assertFalse((self.runs / "t" / "packet").exists())

    def test_a_floor_that_no_judge_can_score(self) -> None:
        for command in (("ship", self.task_dir, self.arm_a), ("init", self.root / "new")):
            with self.subTest(command[0]):
                done = eval_cli(*command, "--floor", "80")
                self.assert_error(done, "to be a whole number from 0 to 10, got `80`")

    def test_a_task_that_is_not_there(self) -> None:
        done = eval_cli("check", self.root / "no-task", self.arm_a)
        self.assert_error(done, "no-task` to be a task fixture")

    def test_a_task_named_after_a_folder_outside_runs_deletes_nothing(self) -> None:
        precious = self.write("victim/packet/precious.txt", "")
        for name in ("../victim", str(self.root / "victim")):
            with self.subTest(name):
                self.manifest(name=name, seed="s", judge_floor=8)
                done = self.run_cli("pack", self.arm_a, self.arm_b)
                self.assert_error(done, "`name` to be a plain folder name")
                self.assertTrue(precious.exists())

    def test_a_card_that_cannot_be_read(self) -> None:
        self.run_cli("pack", self.arm_a, self.arm_b)
        self.assert_error(self.run_cli("record", self.root / "no-card.md"), "no-card.md")

    def test_a_ledger_that_is_no_ledger(self) -> None:
        self.write("runs/t/ledger.json", "[]")
        for command in ("check", "grade", "ship"):
            with self.subTest(command):
                done = self.run_cli(command, self.arm_a)
                self.assert_error(done, "to be a ledger, but ledger is not an object")

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_file_that_cannot_be_read(self) -> None:
        self.write("arm-a/locked.txt", "").chmod(0)
        self.assert_error(self.run_cli("grade", self.arm_a), "locked.txt")

    def test_a_bug_ends_in_one_line_too(self) -> None:
        self.addCleanup(setattr, harness, "run_tests", harness.run_tests)
        harness.run_tests = lambda _arm, _tests: None  # type: ignore  # the bug in question
        done = self.run_cli("check", self.arm_a)
        self.assert_error(done, "check: internal error: TypeError: ")


PYTHON = (sys.executable,)
UNDER_NOHUP = ("sh", "-c", 'trap "" HUP; exec "$0" "$@"', sys.executable)


class TestProgram(FolderTest):
    def program(self, *args: object, python: tuple[str, ...] = PYTHON) -> subprocess.Popen[str]:
        """Start agent_eval.py as a program of its own."""
        command = [*python, str(ROOT / "agent_eval.py"), "--runs", str(self.runs)]
        return subprocess.Popen(
            [*command, *map(str, args)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def hanging(self, python: tuple[str, ...] = PYTHON) -> tuple[subprocess.Popen[str], int]:
        """Start a check that hangs; return it with the id of the process its arm runs in."""
        pid = self.root / "pid"
        pid.unlink(missing_ok=True)
        tell = f"print(os.getpid(), file=open({str(pid)!r}, 'w'), flush=True)"
        arm = self.arm(solution=f"import os, time\n{tell}\ntime.sleep(60)\n")
        process = self.program("check", self.task_dir, arm, python=python)
        while process.poll() is None and not (pid.exists() and pid.read_text().endswith("\n")):
            time.sleep(0.01)
        return process, int(pid.read_text())

    def test_it_exits_with_the_code_of_the_command(self) -> None:
        for args, status, text in (
            (("--version",), 0, f"agent_eval.py {harness.__version__}\n"),
            (("ship", self.task_dir, self.arm()), 1, "never run (agent_eval.py check)\n"),
            (("ship", self.root, self.arm()), 2, "ship: Expected `"),
            ((), 2, "usage: agent_eval.py [-h]"),
        ):
            with self.subTest(args=args):
                process = self.program(*args)
                out, _ = process.communicate()
                self.assertEqual(process.returncode, status, out)
                self.assertIn(text, out)

    def test_a_signal_to_stop_ends_the_arm_as_well(self) -> None:
        for number in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(number):
                process, arm = self.hanging()
                process.send_signal(number)
                self.assertEqual(process.communicate(), ("", None))
                self.assertEqual(process.returncode, 128 + number)
                self.assertTrue(ends_soon(arm))

    def test_a_hangup_does_not_end_a_run_under_nohup(self) -> None:
        process, _ = self.hanging(UNDER_NOHUP)
        process.send_signal(signal.SIGHUP)
        process.send_signal(signal.SIGTERM)
        process.communicate()
        self.assertEqual(process.returncode, 128 + signal.SIGTERM)

    def test_it_runs_with_the_docstrings_stripped(self) -> None:
        process = self.program("check", self.task_dir, self.arm(), python=(*PYTHON, "-OO"))
        out, _ = process.communicate()
        self.assertEqual(process.returncode, 0, out)

    def test_several_arms_can_be_graded_at_once(self) -> None:
        arms = [self.arm(f"arm-{number}") for number in range(4)]
        for process in [self.program("grade", self.task_dir, arm) for arm in arms]:
            out, _ = process.communicate()
            self.assertEqual(process.returncode, 0, out)
        self.assertEqual(sorted(self.ledger()["arms"]), [arm.name for arm in arms])


if __name__ == "__main__":
    unittest.main()
