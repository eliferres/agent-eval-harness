"""The scorecard: the template a judge fills in, and the checks a filled one must pass."""

from __future__ import annotations

import re

from .records import SUBMISSIONS, Scorecard, Slot

SCORECARD_TEMPLATE = """# Scorecard - {task}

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
"""

TITLE = re.compile(r"^#\s+Scorecard\s+-\s+(.+?)\s*$", re.MULTILINE)
SECTION = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
FIELD = re.compile(r"([A-Za-z][A-Za-z ]*):\s*(.*)")

Fields = dict[str, str]  # what a judge wrote, by the name the template gives it


def _fields(body: str, names: tuple[str, ...], section: str = "") -> Fields:
    """Read the named fields from a part of a card; ValueError when one is given twice."""
    fields: Fields = {}
    for line in body.splitlines():
        match = FIELD.fullmatch(line.strip())
        name = match[1].rstrip().capitalize() if match else ""
        if not match or name not in names:
            continue
        if name in fields:
            where = f"{section}.{name}" if section else name
            raise ValueError(
                f"Expected `{where}` to be given once, got `{fields[name]}` and `{match[2]}`"
            )
        fields[name] = match[2]
    return fields


def _section(card: list[str], section: str, names: tuple[str, ...]) -> Fields:
    """Read one section of a card that SECTION has split; ValueError unless it is there once."""
    titles = [title.lower() for title in card[1::2]]
    if section not in titles:
        raise ValueError(f"Expected the scorecard to have a `## {section}` section")
    if titles.count(section) > 1:
        raise ValueError(f"Expected one `## {section}` section, got {titles.count(section)}")
    return _fields(card[2 * titles.index(section) + 2], names, section)


def _is_filled(value: str) -> bool:
    return value != "" and not value.startswith("<")


def _submission(slot: Slot, fields: Fields) -> tuple[int, str]:
    """Return a submission's score and the notes on it."""
    raw = fields.get("Score", "")
    try:
        score = int(raw)
    except ValueError:
        raise ValueError(f"Expected `{slot}.Score` to be an integer 0-10, got `{raw}`") from None
    if not 0 <= score <= 10:
        raise ValueError(f"Expected `{slot}.Score` to be within 0-10, got `{score}`")
    notes = fields.get("Notes", "")
    if not _is_filled(notes):
        raise ValueError(f"Expected `{slot}.Notes` to be filled in, got `{notes}`")
    return score, notes


def _winner(verdict: Fields) -> Slot:
    raw = verdict.get("Winner", "")
    for slot in SUBMISSIONS:
        if raw == slot:
            return slot
    names = ", ".join(SUBMISSIONS)
    raise ValueError(f"Expected `verdict.Winner` to be one of {names}, got `{raw}`")


def _graft(verdict: Fields) -> tuple[bool, str]:
    """Return whether the loser was read for ideas worth taking, and what was found."""
    reviewed = verdict.get("Graft reviewed", "").lower()
    if reviewed not in ("yes", "no"):
        raise ValueError(f"Expected `verdict.Graft reviewed` to be yes or no, got `{reviewed}`")
    notes = verdict.get("Graft notes", "")
    if not _is_filled(notes):
        raise ValueError(
            f"Expected `verdict.Graft notes` to say what the loser does better, got `{notes}`"
        )
    return reviewed == "yes", notes


def parse_scorecard(text: str, task_name: str) -> Scorecard:
    """Read a filled scorecard; ValueError says which part of the template it does not fill."""
    title = TITLE.search(text)
    parts = SECTION.split(text)  # the header, then the title and the body of each section
    header = _fields(parts[0], ("Judge",))
    first, second = (_section(parts, slot, ("Score", "Notes")) for slot in SUBMISSIONS)
    verdict = _section(parts, "verdict", ("Winner", "Graft reviewed", "Graft notes"))

    score_1, notes_1 = _submission("submission-1", first)
    score_2, notes_2 = _submission("submission-2", second)
    winner = _winner(verdict)
    reviewed, graft_notes = _graft(verdict)
    card: Scorecard = {
        "task": title[1] if title else "",
        "judge": header.get("Judge", ""),
        "scores": {"submission-1": score_1, "submission-2": score_2},
        "notes": {"submission-1": notes_1, "submission-2": notes_2},
        "winner": winner,
        "graft_reviewed": reviewed,
        "graft_notes": graft_notes,
    }
    check_card(card, task_name)
    return card


def check_card(card: Scorecard, task_name: str) -> None:
    """Raise ValueError unless a card is this task's, is signed, and picks the better score.

    Checked when a card is recorded, and again at ship, because a ledger can hold a card filed by a
    version that did not check. A card written for another task would unblind this one with someone
    else's verdict, and a winner passes the judge leg whatever its score.
    """
    if card.get("task") != task_name:
        got = f"# Scorecard - {card['task']}" if card.get("task") else "no title"
        raise ValueError(
            f"Expected the scorecard to be titled `# Scorecard - {task_name}`, got `{got}`"
        )
    judge = card.get("judge", "")
    if not _is_filled(judge):
        raise ValueError(f"Expected `Judge` to name who or what judged this, got `{judge}`")
    score = card["scores"][card["winner"]]
    best = max(card["scores"][slot] for slot in SUBMISSIONS)
    if score < best:
        raise ValueError(
            "Expected `verdict.Winner` to be scored no lower than the other submission, "
            f"got {card['winner']} at {score} against {best}"
        )
