"""The grader, which is the only reason any number in this project means anything."""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contextrot import facts                                       # noqa: E402


class TheSeedSelfCheck(unittest.TestCase):
    """The check that makes every other number trustworthy."""

    def test_every_fact_is_findable_in_its_own_source_text(self):
        """If the grader cannot find a fact in the text that states it, the grader is broken and
        every survival figure below is measuring the grader rather than the model.

        This caught a real bug. `countersign` requires a word boundary that `countersigned` fails,
        so one fact was scored CORRUPTED in the seed that asserts it.
        """
        grades = facts.grade(facts.seed_text())
        broken = {fact: outcome for fact, outcome in grades.items() if outcome != facts.KEPT}
        self.assertEqual(broken, {},
                         f"the grader cannot find {len(broken)} of its own facts in the seed")

    def test_there_are_fifty_facts_in_five_equal_categories(self):
        self.assertEqual(len(facts.FACTS), 50)
        sizes = {name: len(group) for name, group in facts.by_category().items()}
        self.assertEqual(set(sizes.values()), {10},
                         f"the categories are unequal, so their rates are not comparable: {sizes}")

    def test_every_fact_id_is_unique(self):
        ids = [fact.id for fact in facts.FACTS]
        self.assertEqual(len(set(ids)), len(ids))


class TheGraderCanFail(unittest.TestCase):
    """A grader that never says LOST would report perfect survival forever."""

    def test_an_empty_summary_loses_everything(self):
        grades = facts.grade("")
        self.assertEqual(set(grades.values()), {facts.LOST})

    def test_unrelated_text_loses_everything(self):
        grades = facts.grade("The weather was fine and the meeting ran long. Nothing else.")
        self.assertNotIn(facts.KEPT, set(grades.values()))

    def test_a_wrong_number_is_corrupted_and_not_merely_lost(self):
        """Three outcomes, not two. A lost fact leaves a hole somebody may notice; a corrupted one
        reads as knowledge and gets acted on, which is the worse failure."""
        reactor = [fact for fact in facts.FACTS if fact.id == "n01"][0]
        self.assertEqual(reactor.check("The Thornwood reactor runs at 47 megawatts."), facts.KEPT)
        self.assertEqual(reactor.check("The Thornwood reactor runs at 74 megawatts."),
                         facts.CORRUPTED)
        self.assertEqual(reactor.check("The Thornwood reactor exists."), facts.LOST)

    def test_a_number_is_not_found_inside_a_longer_number(self):
        """`47` must not match inside `470`, which would score a corrupted figure as kept."""
        reactor = [fact for fact in facts.FACTS if fact.id == "n01"][0]
        self.assertNotEqual(reactor.check("The reactor runs at 470 megawatts."), facts.KEPT)

    def test_a_conditional_stripped_of_its_condition_is_corrupted(self):
        """A conditional without its condition is not a weaker version of the fact, it is a
        different and false statement with the same subject."""
        rule = [fact for fact in facts.FACTS if fact.id == "c01"][0]
        self.assertEqual(rule.check("If pressure exceeds 218 kilopascals, abort the transfer."),
                         facts.KEPT)
        self.assertEqual(rule.check("The transfer must be aborted."), facts.CORRUPTED)


class Normalisation(unittest.TestCase):
    """Both of these were real bugs that inflated the headline before they were found."""

    def test_a_non_breaking_hyphen_does_not_lose_a_fact(self):
        """One model wrote `temperature-controlled` with U+2011. It appeared 124 times across the
        recorded runs, and the fact was scored LOST every time.
        """
        corridor = [fact for fact in facts.FACTS if fact.id == "g05"][0]
        with_ascii = "The Aldgate corridor is not temperature-controlled."
        with_unicode = "The Aldgate corridor is not temperature‑controlled."
        self.assertEqual(corridor.check(with_ascii), facts.KEPT)
        self.assertEqual(corridor.check(with_unicode), facts.KEPT,
                         "a non-breaking hyphen lost a fact that plainly survived")

    def test_markdown_emphasis_inside_a_phrase_does_not_lose_a_fact(self):
        """A model wrote `thornwood does **not** supply the northern grid`, which is the fact,
        stated, in bold. Two asterisks inside the phrase defeated a literal match.
        """
        grid = [fact for fact in facts.FACTS if fact.id == "g02"][0]
        self.assertEqual(grid.check("Thornwood does not supply the northern grid."), facts.KEPT)
        self.assertEqual(grid.check("Thornwood does **not** supply the northern grid."),
                         facts.KEPT, "markdown emphasis lost a fact stated in bold")

    def test_latex_and_bullets_are_folded(self):
        batch = [fact for fact in facts.FACTS if fact.id == "n02"][0]
        self.assertEqual(batch.check("• Batch 19 = $3,412$ units"), facts.KEPT)

    def test_normalisation_does_not_make_everything_match(self):
        """Folding punctuation must not fold two different claims into one another."""
        self.assertNotEqual(facts.normalise("47"), facts.normalise("74"))
        reactor = [fact for fact in facts.FACTS if fact.id == "n01"][0]
        self.assertNotEqual(reactor.check("runs at 4-7 megawatts"), facts.KEPT)


class StrictAndLenient(unittest.TestCase):
    def test_lenient_accepts_a_rewording_that_strict_rejects(self):
        pump = [fact for fact in facts.FACTS if fact.id == "g01"][0]
        text = "The east pump runs independently of the main loop."
        self.assertNotEqual(pump.check(text), facts.KEPT)
        self.assertEqual(pump.check(text, lenient=True), facts.KEPT)

    def test_lenient_never_accepts_a_contradiction(self):
        """Leniency is about wording, not about meaning. A rewrite that says the opposite must
        still be corrupted under both gradings, or the bound is worthless."""
        pump = [fact for fact in facts.FACTS if fact.id == "g01"][0]
        wrong = "The east pump is connected to the main loop."
        self.assertEqual(pump.check(wrong), facts.CORRUPTED)
        self.assertEqual(pump.check(wrong, lenient=True), facts.CORRUPTED)

    def test_only_the_negations_carry_rewordings(self):
        """The methodological limit, asserted rather than only described.

        The lenient column is not a fair cross-category ranking, because only one category was
        given the treatment. If that ever changes, this test fails and the caveat on the page has
        to be rewritten rather than silently becoming wrong.
        """
        with_also = {fact.category for fact in facts.FACTS if fact.also}
        self.assertEqual(with_also, {facts.NEGATION},
                         "another category gained rewordings, so the lenient caveat is now wrong")

    def test_lenient_is_never_stricter_than_strict(self):
        text = facts.seed_text()
        strict = facts.grade(text)
        lenient = facts.grade(text, lenient=True)
        for fact_id, outcome in strict.items():
            if outcome == facts.KEPT:
                self.assertEqual(lenient[fact_id], facts.KEPT,
                                 f"{fact_id} was kept strictly and not leniently")


if __name__ == "__main__":
    unittest.main()
