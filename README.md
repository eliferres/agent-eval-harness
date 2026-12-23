# agent-eval-harness

agent-eval-harness runs two blind attempts at one spec, holds tests the implementer never sees, and hands both to a judge without saying whose work is whose. It is not a sandbox.

[![ci](https://github.com/eliferres/agent-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/eliferres/agent-eval-harness/actions/workflows/ci.yml)
![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen.svg)

<img src="demo/terminal.svg" width="660" alt="Terminal session showing one arm passing the visible word-wrap tests, then passing the hidden edge tests it was never shown, with both test logs in full.">

The [fde-agent-skills](https://github.com/eliferres/fde-agent-skills) library documents the working methods behind this tool and its sibling tools as agent skills.

## What it does

A model that writes the code and grades it is marking its own homework. Each arm's tests run in a separate process, every recorded result is bound to a hash of the arm's files, the judging packet is bound to the arms it was built from, and `ship` refuses to print its word while a leg is missing, red, or recorded against code that has changed since.

What that is for: keeping agents you already run honest across a run, and catching drift, accidents, and a result that no longer describes the code on disk. What it is not is a sandbox. It runs the arm's code, in the same process as the test runner that judges it, so a submission written to defeat the harness defeats it: eight lines in an arm replace `unittest.TestCase.run` and a solution returning nothing reports five passing tests. If you are grading submissions you do not trust, run this inside a container.

The harness never calls a model. Arms are opaque directories produced by
whatever agent, tool, or human you point at the spec, so it works the
same with any vendor and with a human in either seat.

## Try it

Install it, which puts one command called `agent-eval` on your path. It
is not published to PyPI, so the install reads straight from the repo:

```bash
pipx install git+https://github.com/eliferres/agent-eval-harness
agent-eval --version
```

Or clone it and run the module, which is also how you get the demo task
and the two canned arms:

```bash
git clone https://github.com/eliferres/agent-eval-harness.git
cd agent-eval-harness
python3 agent_eval.py check demo/tasks/word-wrap demo/arms/word-wrap/arm-a
agent-eval check demo/tasks/word-wrap demo/arms/word-wrap/arm-a    # same thing, installed
python3 -m unittest discover -s tests    # zero dependencies, Python 3.9+
```

The full demo runs offline from a fresh clone, with no model calls: two
canned arms are checked in, one of them subtly wrong. Walk it below.

The layout is small. `agent_eval.py` is the CLI with the six subcommands
and the package `eval_harness/` is the core, one module per job: staging,
hashing, shuffle, scorecard, ledger, the four legs.
`demo/tasks/word-wrap/` is a worked task fixture, spec,
brief, visible and hidden tests and seed; `demo/arms/word-wrap/` holds
the two canned arms, arm B failing one hidden edge case; and
`demo/scorecard-filled.md` is a filled scorecard so the flow runs with no
judge. A run writes `runs/<task>/ledger.json`, the audit trail of
results, seed, shuffle mapping and verdict, beside `runs/<task>/packet/`,
the packet for the judge. `tests/` uses real fixtures in temp dirs and
no network.

## How a run works

**A task is a directory, not a prompt.** `SPEC.md` says what to build.
`visible-tests/` is what the implementer may run. `hidden-tests/` holds
the edges it never sees. `judge-brief.md` says what quality means here.
Write it, and the floor in `task.json`, before any arm runs, so that
nobody fits the bar to a result. The harness watches only the tests for
you: `ship` refuses a result when a test folder changed after the run,
and says nothing when the spec, the brief or the floor did.

A test file has to be named `test*.py`, and every subfolder holding one
needs an `__init__.py`, as for unittest discovery. Anything else never
runs, and `grade` warns on standard error about each hidden file that is
left out and looks like tests, by a name containing "test" or an import
of unittest. Tests that an arm brings along do not run either. A skipped
test does not count, nor does one that failed as expected: a leg needs at
least one test of the task that ran and passed.

**Two blind arms.** Two independent attempts at the same spec, each just
a directory of output plus a `meta.json` naming its author. Blindness is
mechanical, not promised: hidden tests live outside the path an arm is
ever given, and `grade` refuses an arm whose files hash-match any hidden
test. An arm has to stand on its own, so one with a link to a folder
outside of it is refused, and so is a test folder with such a link. An
arm that holds a ledger is refused too, because a ledger names the arms.
Run the commands from somewhere else, or name a place outside of the
arms for the `runs/` folder with `--runs`.

**A blind judge.** `pack` builds a judging packet: both arms without
their names and their `meta.json`, shuffled into `submission-1` and
`submission-2` by a deterministic shuffle seeded from the task file. The
judge fills a scorecard. `record` unblinds it. Because the seed and the
mapping are both written to the ledger, anyone can rerun the shuffle and
confirm the unblinding was not invented after the fact.

**The four-legged ship test.** An arm ships only when the visible tests
pass, the hidden tests pass, the blind judge picked it or scored it at
or above `judge_floor` in `task.json`, a whole number from 0 to 10
(`record` refuses a card whose winner is scored below the other
submission, so a pick never overrides the scores), and someone recorded a
yes-or-no on whether the loser had ideas worth grafting. One command
prints all four and refuses while any is red or unrecorded.

## A run on the demo task

Every command below runs from a fresh clone. Output is what the harness
actually prints, trimmed to the last line where a test log precedes it.

**1. Arm A passes the tests it can see, then the ones it cannot.**

```bash
python3 agent_eval.py check demo/tasks/word-wrap demo/arms/word-wrap/arm-a
python3 agent_eval.py grade demo/tasks/word-wrap demo/arms/word-wrap/arm-a
```

```
check: arm-a visible tests PASS (5 ran)
grade: arm-a hidden tests PASS (5 ran, blindness verified)
```

**2. Arm B passes what it can see, and a hidden test catches it.** Arm B
breaks words that are longer than the wrap width. `SPEC.md` forbids that,
the visible tests never probe it, and a hidden test does.

```bash
python3 agent_eval.py check demo/tasks/word-wrap demo/arms/word-wrap/arm-b
python3 agent_eval.py grade demo/tasks/word-wrap demo/arms/word-wrap/arm-b
```

```
check: arm-b visible tests PASS (5 ran)
grade: arm-b hidden tests FAIL (5 ran, blindness verified)
```

Above those last lines, `grade` prints the failing test log itself: arm B
returned `['a', 'super', 'calif', 'ragil', 'istic', 'b']` where the spec
requires `['a', 'supercalifragilistic', 'b']`.

**3. Build the blind packet.**

```bash
python3 agent_eval.py pack demo/tasks/word-wrap demo/arms/word-wrap/arm-a demo/arms/word-wrap/arm-b
```

```
pack: runs/word-wrap/packet
pack: give the judge that directory and nothing above it; the unblinding key is in runs/word-wrap/ledger.json
```

Hand `runs/word-wrap/packet/` to any judge - a second model, a colleague,
yourself tomorrow. It contains the spec, the brief, the scorecard and two
submissions without the arms' names and without any `meta.json`. No other
file is checked for a name, so before the first leg delete from each arm
whatever tells who wrote it, such as a chat log or a tool's settings
folder.

**4. File the scorecard and unblind.** The repo ships one already filled
in, so the demo needs no judge:

```bash
python3 agent_eval.py record demo/tasks/word-wrap demo/scorecard-filled.md
```

```
record: submission-1 = arm-b, score 6/10
record: submission-2 = arm-a, score 9/10
record: winner submission-2 unblinds to arm-a
record: graft reviewed yes - The loser's explicit chunk-then-join split would be the bette...
```

**5. The verdict.**

```bash
python3 agent_eval.py ship demo/tasks/word-wrap demo/arms/word-wrap/arm-a
python3 agent_eval.py ship demo/tasks/word-wrap demo/arms/word-wrap/arm-b
```

```
ship: word-wrap / arm-a
  [green] visible tests  5 passed
  [green] hidden tests   5 passed, blindness verified
  [green] blind judge    picked as submission-2, score 9/10 (floor 8)
  [green] graft review   recorded: The loser's explicit chunk-then-join split would be the bette...
SHIP

ship: word-wrap / arm-b
  [green] visible tests  5 passed
  [ RED ] hidden tests   failing
  [ RED ] blind judge    not picked as submission-1, score 6/10 (floor 8)
  [green] graft review   recorded: The loser's explicit chunk-then-join split would be the bette...
NO SHIP - 2 of 4 legs green
```

`ship` exits 0 only on four green legs, so it drops straight into CI.

**Your own task:** `python3 agent_eval.py init tasks/my-task` scaffolds the
fixture with a fresh seed; fill in `SPEC.md`, the two test directories
and `judge-brief.md`, then run the same five steps.

## Scorecard format

`pack` writes this template into the packet; `record` refuses anything
that does not fill it. Every field is load-bearing, unfilled
placeholders (anything still in angle brackets) are rejected, and the
title has to name the task you are recording:

```markdown
# Scorecard - <task>

Judge: <who or what judged this>

## submission-1
Score: <0-10>
Notes: <why that score>

## submission-2
Score: <0-10>
Notes: <why that score>

## verdict
Winner: <submission-1 or submission-2>
Graft reviewed: <yes or no>
Graft notes: <what the loser does better, or "nothing">
```

## What ship refuses

Five mechanisms, each guarding a way a self-graded evaluation quietly
becomes theatre:

1. **Hidden tests are never in the arm's path.** Tests run in a
   throwaway staging directory built from the arm plus the test folder.
   Nothing is copied back.
2. **`grade` refuses a contaminated arm.** Every file in the arm is
   content-hashed against every hidden test, with blank lines and
   trailing whitespace normalized away so a reformatted copy still
   matches. A file that `visible-tests/` holds as well is not hidden, so
   an arm may keep it. A leak is recorded and the hidden run is skipped,
   so a contaminated arm can never accumulate a green hidden leg.
3. **The unblinding is auditable.** The seed lives in `task.json`, and
   the shuffle is seeded from it plus the arm ids, so re-running `pack`
   reproduces the mapping exactly and a different pair of arms does not
   inherit a known order.
4. **`ship` treats unrecorded as red.** A leg nobody ran and a leg that
   failed print the same verdict: no ship.
5. **A result is tied to the code and the tests it was recorded
   against.** Each test leg stores a sha256 over the arm (the name and the
   bytes of each file, whether it can be executed, and the links to
   folders) and another over the test folder it ran, and `pack` stores the
   arm hash for each arm it puts in the packet, which is what the blind
   judge and graft legs rest on. `ship` recomputes them all and refuses,
   non-zero, when the arm was edited after a leg passed or after the
   packet was built, or when a test folder changed after a leg ran it,
   naming the arm and what it outran. That last one means a result graded
   against a stand-in test set does not survive the real tests being put
   back. A result or a packet carrying no fingerprint at all is refused
   the same way, as unverifiable rather than trusted, with a line saying
   what to re-run. The hash leaves out times, so a file that was only
   touched is no change. `ship` also checks that the directory you name is
   the directory the legs were run against, resolved, so a copy of an arm
   made somewhere else cannot answer for the original, and holds the filed
   scorecard to the checks `record` makes, so a card filed by an earlier
   version cannot skip them.

## Why two arms and a stripped packet

The cheap version of this - ask the model whether its own answer is good
- fails for a boring reason: the same weights that produced the bug
produced the belief that the bug is fine. Comparison sidesteps that. A
judge asked "which of these two is better, and why" is answering a
question its own output cannot fully bias, and the hidden tests catch the
class of error that neither arm nor judge thought about. Leaving out
the names costs one shuffle and removes the largest remaining thumb on
the scale: knowing which submission is the house favourite.

The graft leg exists because a two-arm run throws away half its work by
default. The loser usually has one idea worth keeping, and it is gone
forever the moment its directory is deleted.

## Limitations

- The harness keeps the arms' names, their `meta.json` and build residue
  such as `.git` from the judge. It looks for no name in the other files.
  A judge that also wrote one arm will often recognise its own style, and
  a human reviewer who watched the run knows exactly which is which.
- Two arms is a comparison, not a distribution. It tells you which of two
  attempts is better, never how good either is in absolute terms, and a
  single judge on a single pair is a noisy signal.
- Hidden tests only cover what someone thought to hide. They shift the
  goalposts out of the implementer's sight; they do not make them
  complete.
- The contamination check catches a copied file. An implementer that
  retypes or paraphrases a hidden test defeats it, as does one that never
  had file access in the first place. It takes any two files with the same
  text for a copy, so an arm with a file that holds only `{}` is refused
  when a hidden data file holds the same.
- Task fixtures here are Python and run under `unittest`. Other stacks
  need the runner in `eval_harness.run_tests` swapped for their own command.
- One test run gets 300 seconds. An arm that hangs is killed at the limit
  and its leg goes red with "timed out"; a suite that legitimately takes
  longer needs `TEST_TIMEOUT` in `eval_harness/runner.py` raised. What an
  arm starts is ended with its run, except a process that moved to a
  session or a process group of its own.
- A file in a test folder replaces the arm's file of the same name, and a
  Python module there replaces the arm's module or package of that name. A
  reference `solution.py` left in `hidden-tests/` is graded in place of
  the arm's own, so keep it somewhere else. `grade` warns when that
  happens. A folder of helper modules there needs an `__init__.py`, or an
  arm's module of its name is used in its place.
- An arm's module with the name of a standard one that `unittest` itself
  loads, such as `heapq.py` or `difflib.py`, is never used. The tests get
  Python's own, so do not ask for such a name in a spec.
- A scorecard does not say which packet it was written about. `record`
  takes an old card for a new packet of the same task, so have the judge
  read every new packet.
- The harness is not a sandbox, and an arm's code is trusted that far. It
  runs in the same process as the test runner that judges it, so an arm
  written to defeat the harness defeats it: eight lines replacing
  `unittest.TestCase.run` make a failing solution report five passing tests,
  and no amount of further patching closes that while the design stands.
  Blindness, the fingerprints and the four legs hold against drift and
  accidents, which is what they are for. Submissions you do not trust belong
  in a container.

MIT. See LICENSE.
