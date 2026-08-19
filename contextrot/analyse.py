"""Turn recorded transcripts into survival curves and a ranking of what dies first.

A METHODOLOGICAL LIMIT, stated before any number below is read.

Every fact is graded strictly, by the token declared with it. Ten of the fifty, the negations,
additionally carry a list of rewordings used by the lenient grading. That list was written after
reading the transcripts, and it was written for the negations ONLY, because that is where the
rewording was observed.

So the lenient column is a bound on negations and is NOT a fair ranking across categories. If the
other forty facts had been given the same treatment their lenient scores would rise too, and by an
unknown amount. Every cross-category comparison here therefore uses the STRICT grading, where all
fifty facts are treated identically, and the lenient number is reported only where it is what it
is: an upper bound on how much of the negation category survived in meaning rather than in form.

That distinction changes the headline. Strictly, negations are the worst category in all three
models. Leniently, negations move by four points and every other category by zero, purely because
only they were given rewordings, and on those numbers conditionals would look worst. Reporting the
lenient column as a ranking would be comparing a tuned category against nine untuned ones.

Everything here is offline and pure: it reads the committed JSON and computes. No model is called,
so the analysis can be re-run, checked and disagreed with by anyone holding the same files.

Two things this is careful about.

**A category's survival is reported with its denominator.** "Negations survive 40% of the time" is
worthless without knowing it was ten facts; two of them dying is a different claim from two hundred
of them dying. Every figure carries its count.

**Corruption is ranked separately from loss.** They are not the same failure and averaging them
hides the worse one. A lost fact leaves a hole somebody may notice. A corrupted fact reads as
knowledge and is acted on, so a category with three corruptions is more dangerous than one with
eight losses, and a single "survival rate" would rank them the other way round.
"""

from __future__ import annotations

import json
import os

from . import facts as facts_module


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def load_all(directory: str) -> list:
    runs = []
    if not os.path.isdir(directory):
        return runs
    for name in sorted(os.listdir(directory)):
        if name.endswith(".json"):
            runs.append(load(os.path.join(directory, name)))
    return runs


def curve(run: dict) -> list:
    """Kept, lost and corrupted at each cycle, with the count of facts as the denominator."""
    out = []
    for step in run.get("steps", []):
        grades = step.get("grades", {})
        total = len(grades)
        counts = {outcome: 0 for outcome in (facts_module.KEPT, facts_module.LOST,
                                             facts_module.CORRUPTED)}
        for outcome in grades.values():
            counts[outcome] = counts.get(outcome, 0) + 1
        out.append({
            "cycle": step["cycle"],
            "characters": step.get("characters"),
            "total": total,
            **counts,
            "kept_share": counts[facts_module.KEPT] / total if total else 0.0,
        })
    return out


def by_category(run: dict) -> dict:
    """Per category, per cycle. This is the question the project exists to answer."""
    lookup = {fact.id: fact.category for fact in facts_module.FACTS}
    sizes = {name: 0 for name in facts_module.CATEGORIES}
    for fact in facts_module.FACTS:
        sizes[fact.category] += 1

    out = {name: [] for name in facts_module.CATEGORIES}
    for step in run.get("steps", []):
        tally = {name: {facts_module.KEPT: 0, facts_module.LOST: 0, facts_module.CORRUPTED: 0}
                 for name in facts_module.CATEGORIES}
        for fact_id, outcome in step.get("grades", {}).items():
            category = lookup.get(fact_id)
            if category is not None:
                tally[category][outcome] = tally[category].get(outcome, 0) + 1
        for name in facts_module.CATEGORIES:
            out[name].append({"cycle": step["cycle"], "of": sizes[name], **tally[name]})
    return out


def half_life(run: dict) -> dict:
    """The first cycle at which each category has lost half its facts, or None if it never does.

    None is a real answer and is reported as one. Filling it in with the number of cycles run
    would say a category died at cycle 20 when what happened is that it did not die.
    """
    out = {}
    for name, rows in by_category(run).items():
        found = None
        for row in rows:
            if row["of"] and row[facts_module.KEPT] <= row["of"] / 2:
                found = row["cycle"]
                break
        out[name] = found
    return out


def first_deaths(run: dict) -> list:
    """Every fact, with the cycle it stopped being kept, ordered by how early that was.

    A fact that survives to the end has no death cycle, which is recorded as None rather than as a
    large number, so that sorting cannot quietly rank a survivor as a late casualty.
    """
    deaths = []
    for fact in facts_module.FACTS:
        died = None
        outcome = facts_module.KEPT
        for step in run.get("steps", []):
            grade = step.get("grades", {}).get(fact.id)
            if grade is not None and grade != facts_module.KEPT:
                died = step["cycle"]
                outcome = grade
                break
        deaths.append({"id": fact.id, "category": fact.category, "died": died,
                       "as": outcome if died is not None else None,
                       "statement": fact.statement})
    deaths.sort(key=lambda row: (row["died"] is None, row["died"] or 0, row["id"]))
    return deaths


def ranking(run: dict) -> list:
    """Categories ordered by how badly they fare, with the numbers behind the order.

    Ordered by the share still kept at the LAST cycle, with corruption broken out rather than
    folded in. Two categories can hold the same number of facts and be very different problems if
    one lost them and the other rewrote them.
    """
    rows = []
    for name, cycles in by_category(run).items():
        if not cycles:
            continue
        last = cycles[-1]
        rows.append({
            "category": name,
            "of": last["of"],
            "kept": last[facts_module.KEPT],
            "lost": last[facts_module.LOST],
            "corrupted": last[facts_module.CORRUPTED],
            "kept_share": last[facts_module.KEPT] / last["of"] if last["of"] else 0.0,
            "half_life": half_life(run).get(name),
        })
    rows.sort(key=lambda row: (row["kept_share"], -row["corrupted"], row["category"]))
    return rows


def summarise(run: dict) -> dict:
    if run.get("unavailable"):
        return {"model": run.get("model"), "unavailable": run["unavailable"]}
    steps = run.get("steps", [])
    last = curve(run)[-1] if steps else None
    return {
        "model": run.get("model"),
        "cycles": len(steps) - 1 if steps else 0,
        "wall_seconds": run.get("wall_seconds"),
        "final": last,
        "half_life": half_life(run),
        "ranking": ranking(run),
        # A summary that shrinks to nothing is a different failure from one that keeps rewriting,
        # so the size of the surviving text is reported beside the survival of the facts.
        "characters": [step.get("characters") for step in steps],
        "thinking_returned": any(step.get("thinking_returned") for step in steps),
    }
