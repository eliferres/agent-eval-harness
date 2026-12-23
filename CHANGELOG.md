# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Type hints ship with the package (`py.typed`).
- `grade` warns when a file in `hidden-tests/`, such as a reference `solution.py`, is graded in place of the arm's own.

### Changed
- `eval_harness` is now a package with one module per job. The functions the command line uses are still imported from `eval_harness`, and `eval_harness.run_tests` can still be replaced with a runner of your own. Internal helpers such as `save_ledger` have moved or are gone.
- The name in `task.json` must be a plain folder name, and a judge floor, there or with `--floor`, a whole number from 0 to 10. A floor of 8.5 used to be cut to 8.
- An arm or a test folder with a link to a folder outside of it is refused. Such a link used to be left out of the run, the packet and the contamination check.
- An arm that holds a ledger, or that a command would write one into, is refused. `pack` used to copy that ledger, which names the arms, into the packet.
- A skipped test does not count, and neither does one that failed as expected. A test folder with no other tests used to be a pass.
- The hash of an arm or a test folder also covers which files can be executed and the links to folders. A result from version 1.2.0 still holds.
- Tests in the `__init__.py` of a folder in `hidden-tests/` do not run, as the README says, and `grade` now warns about them.
- `record` refuses a scorecard that gives a field or a section twice. The last one used to win.
- `ship` says that an arm the judge never saw is not in the judged packet, and its judge leg is red whatever the floor.
- `init` on a folder that exists and `record` with no packet write their one line to standard error, like every other error.

### Fixed
- `pack` can no longer delete a folder outside `runs/`. For a task named `../x` it replaced the folder `x/packet` beside `runs/`.
- Only the task's own tests run. Tests that an arm brought along ran and counted as well, so an arm could pass a leg in which no test of the task ran.
- A run passes only when the test runner reports that its tests passed. An arm that ended the process with status 0 after they had failed used to pass.
- The number of tests no longer comes from the log, where an arm that printed "Ran 99 tests" was believed.
- A Python module in a test folder replaces the arm's module or package of that name. An arm's own `utils/` was used in place of `utils.py` in `hidden-tests/`, so a right arm could fail and a wrong one pass.
- `PYTHONOPTIMIZE` no longer reaches the tests. It took every bare `assert` out of them.
- A result is tied to the files as they were before the run. An arm that changed while its tests ran was recorded with the hash of the new files.
- Two commands can write one ledger at the same time. Before, one of the two results was lost, and a reader could meet half a file.
- `pack` holds the ledger while it builds the packet, and leaves the last packet whole when it cannot read a file. Two at the same time, or one that failed or was stopped, could leave the files of one pair of arms under the key of another.
- A folder that the contamination check cannot read is an error. It was skipped, and the arm was called clean.
- `grade` no longer refuses an arm that kept a helper from `visible-tests/` when `hidden-tests/` holds the same file, or an arm with a binary file that only looks like one of the hidden files.
- A file named `meta.json` in a test folder or in a subfolder of an arm is there when the tests run, a link to one of the arm's own folders works, and a script in an arm stays executable and can import the module beside it.
- The tests win every clash of names: a file, a folder or a link of the arm gives way to what they have there. A file against a folder used to end the run or mix up the two.
- What an arm starts ends with the run, unless it moved to a session or a process group of its own, and stopping the command stops the arm. A process left behind used to hold the run open until the time limit.
- An arm no longer reads the standard input or the arguments of the harness, and it may print bytes that are not UTF-8 or a very long log.
- `ship` accepts a packet whose other arm was packed from another folder than the one it was tested in.
- `check .` files the arm under the name of its folder. The name was empty.
- `init --name` writes valid JSON for a name with a quote or a backslash.
- A `task.json` or a ledger with a wrong value in it is refused with one line and exit code 2, not a traceback, and the line names the file. A byte order mark in a manifest or a scorecard is ignored.
- The log holds no colour codes when `FORCE_COLOR` is set, and the command runs under `python -OO`.

## [1.2.0](https://github.com/eliferres/agent-eval-harness/releases/tag/v1.2.0) - 2026-10-02

### Added
- Added packaging, so `pipx install git+https://github.com/eliferres/agent-eval-harness` puts one command, `agent-eval`, on your path; it takes the same subcommands as the module and `agent-eval --version` prints the version. Anything the tool prints about what to run next names the command you invoked, `agent-eval` or `agent_eval.py`.

### Fixed
- A test run now gets 300 seconds. An arm that hangs used to hold the harness open until something outside killed it, which in CI means a job burning to the runner's limit with no verdict; it is now killed at the limit and its leg reads "timed out". The limit is documented under Limitations.
- A ledger file that is valid JSON but not a ledger is now refused with one line at exit 2, the way a corrupt one already was, instead of crashing on whichever key was read first.
- A file in an arm the harness cannot read now gives one line on standard error and exit 2, the exit code the tool documents for bad input, instead of a raw traceback at exit 1.
- An arm can no longer rewrite the hidden tests it is judged by. The test child was handed the caller's whole environment, working directory included, so an arm could walk to the checkout and overwrite the fixture, which poisoned every later run of every arm. The child's environment no longer names a working directory, and `check` and `grade` hash the task's visible and hidden tests before the run and refuse with one line at exit 2 if they moved.
- A test leg that ran no tests is now red. `check` and `grade` decided a leg on the child process's exit status alone, so an arm that ends the run before the first test does, and a test directory nothing is discovered in, both printed PASS with a count of 0 and reached SHIP at exit 0. A leg with a count of zero, or a ledger row carrying no count, is refused.
- A copy of a hidden test parked inside an arm's `__pycache__` directory is now caught. The contamination check reads every file in the arm, build residue included, rather than the staging view that leaves residue out, so `grade` refuses the arm instead of clearing it and letting its hidden leg go green.
- An arm that ships its own `unittest.py` no longer answers for its own test run. `check` and `grade` now run the tests from a clean directory with the real `unittest` imported before the arm's files are reachable, so a fake pass printed by a file inside the arm cannot stand in for the result. A broken solution that used to print a passing log and reach SHIP now fails the visible leg.
- `ship` no longer trusts a result recorded against code that has since changed. Every test leg and the judging packet store a sha256 over the arm's file names and bytes, and `ship` recomputes them for the arm you name and for every arm the packet holds, since the scorecard is a comparison and replacing the loser's code leaves the winner's judgement describing neither side. An arm edited after a leg passed or after the packet the judge scored was built is refused with a non-zero exit naming the arm and what it outran. A result or packet stored without that hash is refused as unverifiable, with a line saying what to re-run. `ship` also checks that the directory you name is the directory the legs were run against, resolved, so a copy of an arm made somewhere else cannot answer for the original.
- `ship` no longer trusts a result recorded against tests that have since changed. An arm graded against a one-test hidden set, with the real hidden tests put back afterwards, printed SHIP at exit 0 while `grade` on the same arm said FAIL. Every test leg now also stores a sha256 of the test folder it ran, and `ship` refuses with a line naming the folder and the leg when it no longer matches. A result recorded by an earlier version carries no such hash and is refused as unverifiable until the legs are re-run.
- `record` now refuses a scorecard whose `Judge` line is blank or still holds its placeholder, and one whose title names a different task, with one line and exit 2. Both used to be filed at exit 0, though the README says unfilled placeholders are refused, so a card written for another task could unblind this one.
- `grade` now warns on standard error about every file in the hidden tests that looks like tests, by a name containing "test" or an import of `unittest`, and that test discovery will never run: one not named `test*.py`, such as `wrap_edges_test.py`, or one in a subfolder with no `__init__.py`. Such files were skipped silently, so one trivial test left beside them carried the hidden leg to green. Support modules the tests import stay quiet. The README states the naming rule.
- The test log `check` and `grade` print is now the same on every supported Python. Each test is named by its id, `module.Class.method`, and tracebacks carry no caret rows; before, Python 3.9 and 3.11 and up named tests differently and drew different tracebacks for the same run.
- `record` now refuses a scorecard whose winner is scored below the other submission, with one line giving both scores, and exit 2. A card scoring the arms 3 and 9 and naming the 3 the winner used to be filed, and that arm's judge leg then went green under a floor of 8. A tie is still accepted.
- `ship` now holds the scorecard in the ledger to the same checks `record` makes: a title naming this task, a filled `Judge` line, and a winner scored no lower than the other submission. A card filed by version 1.1.0 skipped them, so a winner scored 8 against 10 shipped once the legs were re-run. Such a card, which also carries no recorded title, is refused with a line saying to re-run `record`.
- An arm that sits anywhere under a directory named `__pycache__` is now read as the files it holds. The skip list was matched against the whole path, so such an arm staged nothing for the tests and cleared the contamination check without one of its files being read.
- An empty file in an arm is no longer reported as a copy of the hidden tests. Blank lines are normalized away before the comparison, so an ordinary empty `__init__.py` beside an empty one in the hidden tests made `grade` refuse the arm and left its hidden leg red whatever the arm did. Files that normalize to nothing are skipped on both sides.
- A bad task fixture or scorecard path now writes its one error line to standard error, not standard output, so it cannot land in a report that captures what the tool printed. The exit code is still 2.
- `check`, `grade`, `pack` and `ship` now refuse an arm path that is not a directory with one line on standard error and exit 2. A typo used to run the tests against an empty staging directory and write a ledger row for a directory that is not there, build a one-armed judging packet whose blind comparison held one submission, and print a four-leg card that reads as an arm which was evaluated and failed.
- The demo transcript and the terminal picture in the README now come from a real run of every command the walkthrough shows, both `ship` runs included, and are held there by a test that replays the session on every CI run, so nothing the README shows can drift from what the tool prints.

### Changed
- The README now states what the harness defends against and what it does not. The opening promise that it "refuses to ship until all four legs are green" is replaced by what the tool does: each arm's tests in a separate process, every result and the judging packet bound to a hash of the arm's files, and `ship` refusing its word while a leg is missing, red or recorded against code that has changed since. It also says plainly that this is not a sandbox, because an arm's code runs in the same process as the test runner that judges it and an arm written to defeat that can, and points anyone grading submissions they do not trust at a container. The Limitations point about running an arm's code is rewritten to name that limit instead of one narrow mechanism.
- Reshaped the README around the run itself: the sections are now Try it, How a run works, A run on the demo task, Scorecard format and What ship refuses, the file layout is one paragraph under Try it instead of a table, and the license is one closing line. The walkthrough now takes one arm all the way through, `check` then `grade`, before starting the other, instead of grouping both arms under each command. The text under each heading is the text that was there.
- Renamed `eval.py` to `agent_eval.py` and `harness.py` to `eval_harness.py`, so installing this tool cannot shadow another package that owns the generic top-level name `eval` or `harness`.
- `.gitignore` no longer carries an entry for one editor's settings folder; it lists only Python build output, caches, run output and `.DS_Store`.
- The README opens with badges for the license, the supported Python versions and the dependency count beside the CI badge.

## [1.1.0](https://github.com/eliferres/agent-eval-harness/releases/tag/v1.1.0) - 2026-09-03

### Added
- Added a terminal demo to the README's first screen, showing eval.py check and grade against a passing arm and against an arm whose hidden test catches a bug the visible tests never probed.
- Added a test for a judge tie and a test for an arm the ledger has never seen, bringing tests to 0.53x source lines.
- Added macos-latest to the CI matrix alongside ubuntu-latest.

### Changed
- Added the missing return type hint to `iter_files()`, the one function in harness.py that had none.

## [1.0.0](https://github.com/eliferres/agent-eval-harness/releases/tag/v1.0.0) - 2026-08-31

First public release.
