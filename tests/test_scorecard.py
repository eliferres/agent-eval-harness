"""Reading a judge's scorecard."""

from __future__ import annotations

import unittest

from helpers import CARD

from eval_harness import SCORECARD_TEMPLATE, parse_scorecard

FIRST = "Score: 4\nNotes: misses an edge"
REFUSED = {
    "no title": (("# Scorecard - t\n", ""), "titled `# Scorecard - t`, got `no title`"),
    "another task": (("- t\n", "- u\n"), "titled `# Scorecard - t`, got `# Scorecard - u`"),
    "no judge": (("Judge: a colleague\n", ""), "`Judge` to name who or what judged this, got ``"),
    "judge not filled in": (("a colleague", "<who>"), "judged this, got `<who>`"),
    "two judges": (("colleague\n", "colleague\nJudge: b\n"), "`Judge` to be given once"),
    "no section": (("## submission-2", "## other"), "to have a `## submission-2` section"),
    "section twice": (
        ("## submission-2", "## submission-1"),
        "one `## submission-1` section, got 2",
    ),
    "no verdict": (("## verdict", "## the verdict"), "to have a `## verdict` section"),
    "no score": (("Score: 4\n", ""), "`submission-1.Score` to be an integer 0-10, got ``"),
    "score in words": (("Score: 9", "Score: great"), "to be an integer 0-10, got `great`"),
    "score too high": (
        ("Score: 9", "Score: 11"),
        "`submission-2.Score` to be within 0-10, got `11`",
    ),
    "score below zero": (
        ("Score: 4", "Score: -1"),
        "`submission-1.Score` to be within 0-10, got `-1`",
    ),
    "two scores": (
        (FIRST, f"{FIRST}\nScore: 9"),
        "`submission-1.Score` to be given once, got `4` and `9`",
    ),
    "no notes": (("Notes: clean\n", ""), "`submission-2.Notes` to be filled in, got ``"),
    "notes not filled in": (("Notes: clean", "Notes: <why>"), "to be filled in, got `<why>`"),
    "no winner": (("Winner: submission-2\n", ""), "one of submission-1, submission-2, got ``"),
    "winner by arm": (("Winner: submission-2", "Winner: arm-a"), "submission-2, got `arm-a`"),
    "winner scored lower": (
        ("Winner: submission-2", "Winner: submission-1"),
        "scored no lower than the other submission, got submission-1 at 4 against 9",
    ),
    "graft neither yes nor no": (("reviewed: yes", "reviewed: maybe"), "yes or no, got `maybe`"),
    "graft notes not filled in": (("Graft notes: nothing", "Graft notes: <what>"), "got `<what>`"),
}


class TestParseScorecard(unittest.TestCase):
    def test_a_filled_card_is_read_field_by_field(self) -> None:
        self.assertEqual(
            parse_scorecard(CARD, "t"),
            {
                "task": "t",
                "judge": "a colleague",
                "scores": {"submission-1": 4, "submission-2": 9},
                "notes": {"submission-1": "misses an edge", "submission-2": "clean"},
                "winner": "submission-2",
                "graft_reviewed": True,
                "graft_notes": "nothing",
            },
        )

    def test_a_card_that_does_not_fill_the_template_is_refused(self) -> None:
        for label, ((old, new), message) in REFUSED.items():
            with self.subTest(label):
                self.assertIn(old, CARD)
                with self.assertRaises(ValueError) as refused:
                    parse_scorecard(CARD.replace(old, new, 1), "t")
                self.assertIn(message, str(refused.exception))

    def test_the_template_as_it_is_handed_out_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            parse_scorecard(SCORECARD_TEMPLATE.format(task="t"), "t")

    def test_a_tie_can_have_either_winner(self) -> None:
        tie = CARD.replace("Score: 4", "Score: 9")
        for winner in ("submission-1", "submission-2"):
            with self.subTest(winner):
                card = parse_scorecard(
                    tie.replace("Winner: submission-2", f"Winner: {winner}"), "t"
                )
                self.assertEqual(card["winner"], winner)

    def test_case_spacing_and_text_between_the_fields_do_not_matter(self) -> None:
        loose = CARD.replace("Graft reviewed: yes", "  graft Reviewed :  NO  ")
        loose = loose.replace("## verdict", "##  VERDICT  ").replace("\n", "\r\n")
        loose = loose.replace("Notes: clean", "Notes: clean: and short\r\nMore about it.\r\nBy: me")
        card = parse_scorecard(loose, "t")
        self.assertFalse(card["graft_reviewed"])
        self.assertEqual(card["notes"]["submission-2"], "clean: and short")


if __name__ == "__main__":
    unittest.main()
