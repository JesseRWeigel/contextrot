"""The analysis, and the honesty rules it is supposed to follow.

Every test here corresponds to a sabotage that moved the numbers while nothing failed.
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contextrot import analyse, facts                              # noqa: E402

RUNS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "runs")


def load():
    runs = [run for run in analyse.load_all(RUNS) if run.get("steps")]
    for run in runs:
        for step in run["steps"]:
            step["grades"] = facts.grade(step["text"])
    return runs


def synthetic(sequence):
    """A run whose grades are dictated, so a claim can be checked against a known answer."""
    steps = []
    for cycle, outcomes in enumerate(sequence):
        steps.append({"cycle": cycle, "text": "", "characters": 0,
                      "grades": {fact.id: outcomes.get(fact.id, facts.KEPT)
                                 for fact in facts.FACTS}})
    return {"model": "synthetic", "steps": steps}


class TheRecordedRuns(unittest.TestCase):
    def test_there_are_runs_to_analyse(self):
        runs = load()
        self.assertGreaterEqual(len(runs), 1, "no recorded run, so nothing here means anything")
        for run in runs:
            self.assertGreaterEqual(len(run["steps"]), 2)

    def test_cycle_zero_is_the_seed_and_keeps_everything(self):
        """If the first row is not fifty out of fifty, the grader is broken and every later number
        is measuring the grader rather than the model."""
        for run in load():
            first = analyse.curve(run)[0]
            self.assertEqual(first["cycle"], 0)
            self.assertEqual(first["kept"], len(facts.FACTS),
                             f"{run['model']} does not start from a complete seed")

    def test_facts_are_lost_over_the_run(self):
        """The experiment has to have an effect, or the curves are a flat line and the project is
        reporting that nothing happens."""
        for run in load():
            curve = analyse.curve(run)
            self.assertLess(curve[-1]["kept"], curve[0]["kept"],
                            f"{run['model']} lost nothing at all across the whole run")


class Denominators(unittest.TestCase):
    def test_every_category_row_carries_its_denominator(self):
        """"Negations survive 40% of the time" is worthless without knowing it was ten facts."""
        for run in load():
            for name, rows in analyse.by_category(run).items():
                for row in rows:
                    self.assertEqual(row["of"], 10,
                                     f"{name} reported without its denominator")
                    self.assertEqual(row[facts.KEPT] + row[facts.LOST] + row[facts.CORRUPTED],
                                     row["of"], f"{name} outcomes do not sum to its size")

    def test_the_curve_counts_the_three_outcomes_separately(self):
        """Counting everything as kept produces a flat line at fifty, which looks like a result."""
        run = synthetic([
            {},
            {"n01": facts.LOST, "n02": facts.CORRUPTED},
        ])
        last = analyse.curve(run)[-1]
        self.assertEqual(last["kept"], 48)
        self.assertEqual(last[facts.LOST], 1)
        self.assertEqual(last[facts.CORRUPTED], 1)
        self.assertEqual(last["kept"] + last[facts.LOST] + last[facts.CORRUPTED], 50)


class HalfLife(unittest.TestCase):
    def test_a_category_that_never_halves_reports_none(self):
        """None is a real answer. Filling it in with the last cycle says a category died at cycle
        twenty when what happened is that it did not die."""
        run = synthetic([{}, {}, {}])
        for name, value in analyse.half_life(run).items():
            self.assertIsNone(value, f"{name} was reported as halving when nothing was lost")

    def test_a_category_that_halves_reports_the_cycle_it_did(self):
        numbers = [fact.id for fact in facts.FACTS if fact.category == facts.NUMBER]
        run = synthetic([
            {},
            {fact_id: facts.LOST for fact_id in numbers[:3]},
            {fact_id: facts.LOST for fact_id in numbers[:5]},
        ])
        result = analyse.half_life(run)
        self.assertEqual(result[facts.NUMBER], 2)
        self.assertIsNone(result[facts.NAME])


class DeathOrder(unittest.TestCase):
    def test_a_fact_that_survived_is_never_ranked_as_a_casualty(self):
        """Sorting survivors as though they died at a large cycle puts them among the late
        casualties, which is where a reader looks for the facts that nearly made it."""
        numbers = [fact.id for fact in facts.FACTS if fact.category == facts.NUMBER]
        run = synthetic([{}, {numbers[0]: facts.LOST}, {numbers[0]: facts.LOST}])
        deaths = analyse.first_deaths(run)
        self.assertEqual(deaths[0]["id"], numbers[0])
        self.assertEqual(deaths[0]["died"], 1)
        # Everything else survived, and must be reported as such rather than as a late death.
        for row in deaths[1:]:
            self.assertIsNone(row["died"])
        self.assertEqual(sum(1 for row in deaths if row["died"] is None), 49)

    def test_the_order_is_earliest_death_first(self):
        ids = [fact.id for fact in facts.FACTS]
        run = synthetic([
            {},
            {ids[5]: facts.LOST},
            {ids[5]: facts.LOST, ids[2]: facts.LOST},
        ])
        deaths = [row for row in analyse.first_deaths(run) if row["died"] is not None]
        self.assertEqual([row["died"] for row in deaths], [1, 2])


class Ranking(unittest.TestCase):
    def test_corruption_is_ranked_apart_from_loss(self):
        """A category that rewrote three facts is a worse problem than one that dropped three,
        because a corrupted fact reads as knowledge. Folding them together ranks it the other way.
        """
        numbers = [fact.id for fact in facts.FACTS if fact.category == facts.NUMBER]
        names = [fact.id for fact in facts.FACTS if fact.category == facts.NAME]
        run = synthetic([{}, {
            **{fact_id: facts.CORRUPTED for fact_id in numbers[:3]},
            **{fact_id: facts.LOST for fact_id in names[:3]},
        }])
        rows = {row["category"]: row for row in analyse.ranking(run)}
        self.assertEqual(rows[facts.NUMBER]["corrupted"], 3)
        self.assertEqual(rows[facts.NUMBER]["lost"], 0)
        self.assertEqual(rows[facts.NAME]["lost"], 3)
        self.assertEqual(rows[facts.NAME]["corrupted"], 0)
        # Equal survival, so corruption decides, and the corrupted category must rank worse.
        order = [row["category"] for row in analyse.ranking(run)]
        self.assertLess(order.index(facts.NUMBER), order.index(facts.NAME),
                        "a category that corrupted three facts ranked better than one that "
                        "merely lost three")


if __name__ == "__main__":
    unittest.main()


class TheProtocolAndTheHarness(unittest.TestCase):
    """The experiment's provenance, which decides whether the recorded runs answer the question."""

    def test_the_prompt_does_not_tell_the_model_what_to_preserve(self):
        """Asking a model to keep every number and negation measures how well it follows that
        instruction, not what ordinary summarisation costs. The whole result would be about a
        different question, and every recorded run would silently stop being evidence for it.
        """
        from contextrot import harness
        prompt = harness.SUMMARISE.lower()
        for banned in ("number", "negation", "name", "preserve", "verbatim", "exactly",
                       "do not omit", "keep every"):
            self.assertNotIn(banned, prompt,
                             f"the prompt mentions {banned!r}, so it is coaching the model")

    def test_sampling_is_deterministic(self):
        """A run at temperature 0.8 cannot be reproduced, so its transcript stops being evidence
        that anyone else can check."""
        from contextrot import harness
        self.assertEqual(harness.DEFAULT_OPTIONS["temperature"], 0)
        self.assertIn("seed", harness.DEFAULT_OPTIONS)

    def test_the_harness_refuses_to_run_with_a_broken_grader(self):
        """The seed self check. Without it a grader that finds none of its own facts would still
        produce a smooth decay curve, and the curve would be of the grader.
        """
        from contextrot import facts as facts_mod
        from contextrot import harness

        original = facts_mod.FACTS[0].check
        def broken(text, lenient=False):
            return facts_mod.LOST
        try:
            object.__setattr__(facts_mod.FACTS[0], "check", broken)
            with self.assertRaises(RuntimeError) as caught:
                harness.run("no-such-model", cycles=1)
            self.assertIn("its own facts", str(caught.exception))
        finally:
            object.__setattr__(facts_mod.FACTS[0], "check", original)

    def test_a_model_that_cannot_be_reached_raises_rather_than_returning_empty(self):
        """A missing model is a hole in the comparison, not a run with no losses."""
        from contextrot import harness
        with self.assertRaises(harness.ModelUnavailable):
            harness.generate("definitely-not-a-model", "hello", timeout=5)


class TheMeasurementRegrades(unittest.TestCase):
    def test_the_published_numbers_come_from_the_text_and_not_from_the_stored_verdicts(self):
        """The transcripts carry the grades the grader gave when the run happened, and the grader
        has been fixed twice since: it now folds non-breaking hyphens and markdown emphasis, and
        accepts verb inflections. On the recorded runs those fixes change five verdicts.

        A measurement that replayed the stored verdicts would publish the numbers of a grader that
        no longer exists, and no test of the grader itself would notice, because the grader would
        not be being used.
        """
        import json
        import subprocess

        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(RUNS, "gpt-oss_20b.json"), encoding="utf-8") as handle:
            run = json.load(handle)
        final = run["steps"][-1]
        stored = final["grades"]
        fresh = facts.grade(final["text"])
        drifted = {key for key in stored if stored[key] != fresh[key]}
        self.assertTrue(drifted,
                        "the stored and fresh grades agree, so this fixture cannot tell whether "
                        "the measurement regrades")

        published = json.loads(subprocess.run(
            [sys.executable, os.path.join("scripts", "measure.py")],
            cwd=root, capture_output=True, text=True, check=True).stdout)

        # The CURVE is what the regrade feeds, and it is what the page draws. `strict_final` is
        # computed separately from the text and so cannot tell whether the regrade happened; the
        # first version of this test checked it and the sabotage walked straight past.
        reported = published["models"]["gpt-oss:20b"]["curve"][-1]
        expected_kept = sum(1 for outcome in fresh.values() if outcome == facts.KEPT)
        stale_kept = sum(1 for outcome in stored.values() if outcome == facts.KEPT)
        self.assertNotEqual(expected_kept, stale_kept,
                            "the stale and fresh totals agree, so this cannot be checked")
        self.assertEqual(reported["kept"], expected_kept,
                         f"the curve reports {reported['kept']} kept, which is the stale grader's "
                         f"{stale_kept} rather than the current grader's {expected_kept}")
