#!/usr/bin/env python3
"""Blind two-arm evaluation harness for AI agent work.

Six subcommands, in the order you run them:

    init    scaffold a task fixture
    check   run the visible tests for one arm
    grade   blindness check, then the hidden tests
    pack    build the blind judging packet
    record  file a judge's scorecard and unblind it
    ship    print the four legs and refuse while any is red

Everything is written to runs/<task>/ledger.json, which is the audit
trail: what was run, when, with which seed, and how the shuffle mapped.

Stdlib only. Exit 0 on green, 1 on a red or refused verdict, 2 when there
is no verdict to give, such as on bad input.

Usage:
    python agent_eval.py <command> --help
"""

from __future__ import annotations

import argparse
import contextlib
import signal
import sys
from collections.abc import Sequence
from pathlib import Path

import eval_harness as harness
from eval_harness import __version__

GREEN, RED = "[green]", "[ RED ]"


def load_arm(raw: str, runs_dir: Path) -> Path:
    """Return the arm folder named on the command line; ValueError when it cannot be used as one.

    A ledger inside an arm would hand the names of both arms to the judge, and each command that
    writes one would change the arm.
    """
    arm_dir = Path(raw)
    if not arm_dir.is_dir():
        raise ValueError(f"Expected `{arm_dir}` to be an arm directory")
    folder, runs = arm_dir.resolve(), runs_dir.resolve()
    inside = runs if folder in (runs, *runs.parents) else next(harness.ledgers_in(folder), None)
    if inside:
        raise ValueError(
            f"Expected no runs folder in the arm `{arm_dir}`, got `{inside}` - "
            "name one outside with --runs, and move or delete this one"
        )
    # The ledger files an arm under its folder's name, and "." and ".." are not names.
    return folder if arm_dir.name in ("", "..") else arm_dir


def _run(task: harness.Task, arm_dir: Path, tests: str) -> harness.Result:
    """Run one of the task's test folders; ValueError when the arm rewrote the tests meanwhile."""
    before = harness.fixture_fingerprint(task["dir"])
    rests_on = harness.fingerprints(arm_dir, task["dir"] / tests)
    result = harness.run_tests(arm_dir, task["dir"] / tests)
    harness.check_fixture(task["dir"], before)
    return {**rests_on, **result}  # a runner of your own may not say what its result rests on


def cmd_init(args: argparse.Namespace) -> int:
    """Scaffold a task fixture with a fresh seed."""
    task_dir = Path(args.task)
    harness.scaffold(task_dir, args.name or task_dir.name, args.floor)
    print(f"init: scaffolded {task_dir} (fill SPEC.md and the two test dirs before running an arm)")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Run the visible tests for one arm and file the result."""
    task, runs = harness.load_task(Path(args.task)), Path(args.runs)
    arm_dir = load_arm(args.arm, runs)
    result = _run(task, arm_dir, harness.VISIBLE)
    with harness.open_ledger(runs, task["name"]) as ledger:
        harness.record_result(ledger, arm_dir, "visible", result, task["dir"])
    print(result["output"])
    outcome = "PASS" if result["ok"] else "FAIL"
    print(f"check: {arm_dir.name} visible tests {outcome} ({result['ran']} ran)")
    return 0 if result["ok"] else 1


def cmd_grade(args: argparse.Namespace) -> int:
    """Refuse an arm that holds a hidden test; run the hidden tests against any other."""
    task, runs = harness.load_task(Path(args.task)), Path(args.runs)
    arm_dir = load_arm(args.arm, runs)
    for name in harness.undiscovered(task["dir"] / harness.HIDDEN):
        print(
            f"grade: warning: hidden test file `{name}` will not run: test discovery reads only "
            "files named test*.py, in folders holding an __init__.py",
            file=sys.stderr,
        )
    for name in harness.replaced(arm_dir, task["dir"] / harness.HIDDEN):
        print(
            f"grade: warning: `{name}` from the hidden tests is graded in place of the arm's own",
            file=sys.stderr,
        )
    blindness = harness.check_blindness(arm_dir, task)
    result = _run(task, arm_dir, harness.HIDDEN) if blindness["clean"] else None
    with harness.open_ledger(runs, task["name"]) as ledger:
        arm = harness.record_result(ledger, arm_dir, "blindness", blindness, task["dir"])
        if result is None:
            arm.pop("hidden", None)
        else:
            harness.record_result(ledger, arm_dir, "hidden", result, task["dir"])
    if result is None:
        for leak in blindness["leaks"]:
            print(f"grade: {leak}")
        print(f"grade: REFUSED - {arm_dir.name} holds a copy of the hidden tests")
        return 1
    print(result["output"])
    outcome = "PASS" if result["ok"] else "FAIL"
    print(f"grade: {arm_dir.name} hidden tests {outcome} ({result['ran']} ran, blindness verified)")
    return 0 if result["ok"] else 1


def cmd_pack(args: argparse.Namespace) -> int:
    """Build the blind judging packet and file its key."""
    task, runs = harness.load_task(Path(args.task)), Path(args.runs)
    arms = [load_arm(arm, runs) for arm in args.arms]
    # The ledger is held from here on, so the packet on disk is the one whose key it holds.
    with harness.open_ledger(runs, task["name"]) as ledger:

        def forget() -> None:
            """Take the last packet, and the card about it, out of the ledger on disk."""
            ledger["packet"] = ledger["scorecard"] = None
            harness.save_ledger(runs, task["name"], ledger)

        packet = ledger["packet"] = harness.build_packet(task, arms, runs, forget)
    print(f"pack: {packet['packet']}")
    print(
        "pack: give the judge that directory and nothing above it; "
        f"the unblinding key is in {harness.ledger_path(runs, task['name'])}"
    )
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    """File a filled scorecard and say which arm is which."""
    task = harness.load_task(Path(args.task))
    with harness.open_ledger(Path(args.runs), task["name"]) as ledger:
        packet = ledger.get("packet")
        if not packet:
            raise ValueError(f"no packet for {task['name']} - run pack first")
        text = Path(args.scorecard).read_text(encoding="utf-8-sig")  # an editor may add a BOM
        card = ledger["scorecard"] = harness.parse_scorecard(text, task["name"])
    order = packet["order"]
    for slot in harness.SUBMISSIONS:
        print(f"record: {slot} = {order[slot]}, score {card['scores'][slot]}/10")
    print(f"record: winner {card['winner']} unblinds to {order[card['winner']]}")
    reviewed = "yes" if card["graft_reviewed"] else "NO"
    print(f"record: graft reviewed {reviewed} - {harness.short(card['graft_notes'])}")
    return 0


def cmd_ship(args: argparse.Namespace) -> int:
    """Print the four legs for one arm, or why the ledger can no longer answer for it."""
    task, runs = harness.load_task(Path(args.task)), Path(args.runs)
    arm_dir = load_arm(args.arm, runs)
    floor = task["judge_floor"] if args.floor is None else harness.check_floor(args.floor)
    ledger = harness.load_ledger(runs, task["name"])
    print(f"ship: {task['name']} / {arm_dir.name}")
    refused = harness.refusals(ledger, arm_dir, task)
    if refused:
        for reason in refused:
            print(f"ship: REFUSED - {reason}")
        return 1
    legs = harness.ship_legs(ledger, arm_dir.name, floor)
    for leg in legs:
        print(f"  {GREEN if leg.green else RED} {leg.name:<14} {leg.detail}")
    green = sum(leg.green for leg in legs)
    if green == len(legs):
        print("SHIP")
        return 0
    print(f"NO SHIP - {green} of {len(legs)} legs green")
    return 1


def build_parser() -> argparse.ArgumentParser:
    """Build the parser. With no prog, it names what was started: agent-eval or agent_eval.py."""
    parser = argparse.ArgumentParser(
        description="Blind two-arm evaluation harness for AI agent work."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--runs", default="runs", help="where ledgers and packets are written")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="scaffold a task fixture")
    init.add_argument("task")
    init.add_argument("--name", help="task name (default: the directory name)")
    init.add_argument("--floor", type=int, default=8, help="judge score floor for shipping")
    init.set_defaults(func=cmd_init)

    for name, func, summary in (
        ("check", cmd_check, "run the visible tests for one arm"),
        ("grade", cmd_grade, "blindness check, then the hidden tests"),
    ):
        leg = commands.add_parser(name, help=summary)
        leg.add_argument("task")
        leg.add_argument("arm")
        leg.set_defaults(func=func)

    pack = commands.add_parser("pack", help="build the blind judging packet")
    pack.add_argument("task")
    pack.add_argument("arms", nargs=2)
    pack.set_defaults(func=cmd_pack)

    record = commands.add_parser("record", help="file a filled scorecard and unblind it")
    record.add_argument("task")
    record.add_argument("scorecard")
    record.set_defaults(func=cmd_record)

    ship = commands.add_parser("ship", help="print the four legs and the verdict")
    ship.add_argument("task")
    ship.add_argument("arm")
    ship.add_argument("--floor", type=int, help="override the task's judge score floor")
    ship.set_defaults(func=cmd_ship)
    return parser


def _stop(number: int, _frame: object) -> None:
    raise SystemExit(128 + number)  # what a shell reports for a program that a signal ended


def _clean_up_when_stopped() -> None:
    """Let a signal to stop raise an exception, which ends a run and removes its folders.

    An arm runs in a session of its own. If the harness just died, the arm would go on.
    """
    with contextlib.suppress(AttributeError, ValueError):  # no SIGHUP on Windows; not in a thread
        for number in (signal.SIGTERM, signal.SIGHUP):
            if signal.getsignal(number) == signal.SIG_DFL:  # nohup has SIGHUP ignored
                signal.signal(number, _stop)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and return its exit code: 0 green, 1 red or refused, 2 no verdict."""
    args = build_parser().parse_args(argv)
    _clean_up_when_stopped()
    try:
        return int(args.func(args))
    except (ValueError, OSError) as error:
        print(f"{args.command}: {error}", file=sys.stderr)
    except Exception as error:  # a traceback would exit 1, which stands for a red verdict
        print(f"{args.command}: internal error: {type(error).__name__}: {error}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
