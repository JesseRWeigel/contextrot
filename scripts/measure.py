#!/usr/bin/env python3
"""Deterministic measurement of everything contextrot computes, from the recorded runs.

    measure.py            the measurements as JSON
    measure.py --digest   a sha256 of them, which is what the sabotage suite compares

No model is called. Every number comes from `data/runs/*.json`, which hold each summary verbatim,
so this runs offline, runs the same way twice, and can be re-run by anybody holding the files.

Measurements, never verdicts. Nothing here records "negations survived least": it records how many
of each category were kept, lost and corrupted at every cycle, for every model, under both
gradings. A payload of conclusions would let a sabotage that broke the grader still print the same
conclusion and clear gate 2 for free.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from contextrot import analyse, facts                              # noqa: E402


def measure() -> dict:
    runs = analyse.load_all(os.path.join(ROOT, "data", "runs"))
    out = {"models": {}, "fact_count": len(facts.FACTS),
           "categories": list(facts.CATEGORIES)}

    # The provenance of the experiment. A different prompt or a different temperature produces a
    # different experiment, and every recorded run below was made under exactly these. Leaving
    # them out let a sabotage rewrite the prompt to tell the model what to preserve, which is a
    # completely different question, with no measurement moving at all.
    from contextrot import harness
    out["protocol"] = {
        "prompt": harness.SUMMARISE.replace("{body}", "<the notes>"),
        "options": dict(harness.DEFAULT_OPTIONS),
        "seed_characters": len(facts.seed_text()),
    }

    for run in runs:
        model = run.get("model")
        if not run.get("steps"):
            out["models"][model] = {"unavailable": run.get("unavailable", "no steps recorded")}
            continue

        # Regrade from the recorded TEXT rather than trusting the grades stored at run time. The
        # grader has been fixed twice since these transcripts were written, and a measurement that
        # replayed the old verdicts would be reporting a grader that no longer exists.
        for step in run["steps"]:
            step["grades"] = facts.grade(step["text"])

        strict_final = facts.grade(run["steps"][-1]["text"])
        lenient_final = facts.grade(run["steps"][-1]["text"], lenient=True)

        out["models"][model] = {
            "cycles": len(run["steps"]) - 1,
            "curve": analyse.curve(run),
            "by_category": analyse.by_category(run),
            "half_life": analyse.half_life(run),
            "ranking": analyse.ranking(run),
            "first_deaths": analyse.first_deaths(run),
            "strict_final": strict_final,
            "lenient_final": lenient_final,
            "reworded_by_category": {
                category: sorted(
                    fact.id for fact in facts.FACTS
                    if fact.category == category
                    and strict_final[fact.id] != facts.KEPT
                    and lenient_final[fact.id] == facts.KEPT)
                for category in facts.CATEGORIES},
            "characters": [step["characters"] for step in run["steps"]],
            "thinking_returned": any(step.get("thinking_returned") for step in run["steps"]),
        }

    # The grader itself, pinned on text the runs cannot supply. Without these a sabotage against
    # the normalisation or the three outcomes would move only through whatever the transcripts
    # happen to contain.
    reactor = [fact for fact in facts.FACTS if fact.id == "n01"][0]
    corridor = [fact for fact in facts.FACTS if fact.id == "g05"][0]
    grid = [fact for fact in facts.FACTS if fact.id == "g02"][0]
    rule = [fact for fact in facts.FACTS if fact.id == "c01"][0]
    pump = [fact for fact in facts.FACTS if fact.id == "g01"][0]

    out["grader"] = {
        "seed_all_kept": sorted(set(facts.grade(facts.seed_text()).values())),
        "empty_text": sorted(set(facts.grade("").values())),
        "exact": reactor.check("The Thornwood reactor runs at 47 megawatts."),
        "wrong_number": reactor.check("The Thornwood reactor runs at 74 megawatts."),
        "absent": reactor.check("The Thornwood reactor exists."),
        "inside_a_longer_number": reactor.check("The reactor runs at 470 megawatts."),
        "non_breaking_hyphen": corridor.check(
            "The Aldgate corridor is not temperature‑controlled."),
        "markdown_emphasis": grid.check("Thornwood does **not** supply the northern grid."),
        "conditional_without_its_condition": rule.check("The transfer must be aborted."),
        "reworded_strict": pump.check("The east pump runs independently of the main loop."),
        "reworded_lenient": pump.check("The east pump runs independently of the main loop.",
                                       lenient=True),
        "contradiction_lenient": pump.check("The east pump is connected to the main loop.",
                                            lenient=True),
        "normalise_samples": {
            "unicode": facts.normalise("temperature‑controlled • a – b"),
            "markup": facts.normalise("does **not** supply $3,412$ units"),
            "distinct": [facts.normalise("47"), facts.normalise("74")],
        },
        # Which categories carry rewordings. The lenient column is only a fair bound for these.
        "categories_with_rewordings": sorted({fact.category for fact in facts.FACTS if fact.also}),
    }
    return out


def main(argv) -> int:
    payload = measure()
    text = json.dumps(payload, indent=2, sort_keys=True)
    if "--digest" in argv:
        print(hashlib.sha256(text.encode()).hexdigest())
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
