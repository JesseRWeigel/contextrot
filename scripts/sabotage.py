#!/usr/bin/env python3
"""Break contextrot on purpose and require the suite to notice.

Three gates. A sabotage counts only if it APPLIES, CHANGES the measured fingerprint, and is then
CAUGHT. A dormant guard inverts the second: it is code that only fires on input the measurement
does not contain, so its removal must not move the output and the suite must fail anyway.

The null control runs first: an unmodified copy in a DIFFERENTLY NAMED directory must fingerprint
identically, or gate 2 is free for every attack below.

Nothing here calls a model. The transcripts are recorded, so a sabotage against the GRADER is
visible immediately in the regraded numbers, which is the part of this project that can actually
be wrong: the experiment ran once and the grading is what turns it into a claim.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEP_TIMEOUT = 300
DID_NOT_TERMINATE = "<did not terminate>"

# (name, file, find, replace, dormant)
SABOTAGES = [
    # ---- the grader, which is where a wrong number would come from
    ("a missing fact is scored as kept", "contextrot/facts.py",
     r"        return LOST", "        return KEPT", False),
    ("a wrong value is scored as lost rather than corrupted", "contextrot/facts.py",
     r"        for bad in self\.wrong:\n            if _any_present\(haystack, bad\):\n"
     r"                return CORRUPTED",
     "        for bad in self.wrong:\n            if False:\n                return CORRUPTED",
     False),
    ("a conditional keeps its score without its condition", "contextrot/facts.py",
     r"            for extra in self\.context:\n                if not _any_present\(haystack, extra\):\n"
     r"                    return CORRUPTED",
     "            for extra in self.context:\n                if False:\n                    return CORRUPTED",
     False),
    ("word boundaries are dropped, so 47 matches inside 470", "contextrot/facts.py",
     r'    left = r"\\b" if needle\[:1\]\.isalnum\(\) else ""\n'
     r'    right = r"\\b" if needle\[-1:\]\.isalnum\(\) else ""',
     '    left = ""\n    right = ""', False),
    ("punctuation folding is removed, so a non-breaking hyphen loses a fact",
     "contextrot/facts.py",
     r"    for source, target in FOLD\.items\(\):\n        text = text\.replace\(source, target\)",
     "    pass", False),
    ("markup stripping is removed, so a fact stated in bold is lost", "contextrot/facts.py",
     r"    for markup in \(", "    for markup in ():  # was: (", False),
    ("hyphens are no longer treated as spaces inside a compound", "contextrot/facts.py",
     r'    text = text\.replace\("-", " "\)', "    pass", False),
    ("alternative spellings are ignored, so only the first is accepted",
     "contextrot/facts.py",
     r'    return any\(_present\(haystack, normalise\(part\.lower\(\)\)\) for part in token\.split\("\|"\) if part\)',
     '    return _present(haystack, normalise(token.split("|")[0].lower()))', False),
    ("lenient grading is applied everywhere, so the strict column disappears",
     "contextrot/facts.py",
     r"        keys = \[self\.key\] \+ \(\[str\(item\) for item in self\.also\] if lenient else \[\]\)",
     "        keys = [self.key] + [str(item) for item in self.also]", False),

    # ---- the analysis
    ("a category's denominator is dropped", "contextrot/analyse.py",
     r'            out\[name\]\.append\(\{"cycle": step\["cycle"\], "of": sizes\[name\], \*\*tally\[name\]\}\)',
     '            out[name].append({"cycle": step["cycle"], "of": 0, **tally[name]})', False),
    ("a category that never halves is reported as halving at the last cycle",
     "contextrot/analyse.py",
     r"        found = None\n        for row in rows:",
     "        found = len(rows)\n        for row in rows:", False),
    # REMOVED, with the reason kept rather than the attack quietly dropped. The sort
    # `(died is None, died or 0, id)` and the sort `(died or 999, id)` are the same ordering for
    # any run shorter than 999 cycles: both put survivors last and order them by id. It is not a
    # weaker sort, it is the same one written differently, so no measurement can move and no test
    # can catch it. The property itself is held by
    # test_a_fact_that_survived_is_never_ranked_as_a_casualty.
    ("corruption is folded into loss, hiding the worse failure", "contextrot/analyse.py",
     r'    rows\.sort\(key=lambda row: \(row\["kept_share"\], -row\["corrupted"\], row\["category"\]\)\)',
     '    rows.sort(key=lambda row: (row["kept_share"], row["category"]))', True),
    ("the curve counts every outcome as kept", "contextrot/analyse.py",
     r"            counts\[outcome\] = counts\.get\(outcome, 0\) \+ 1",
     "            counts[facts_module.KEPT] = counts.get(facts_module.KEPT, 0) + 1", False),

    # ---- the harness, which decides whether the experiment is honest
    ("the seed self check is disarmed, so a broken grader produces a curve anyway",
     "contextrot/harness.py",
     r"    if any\(outcome != facts_module\.KEPT for outcome in zero\.values\(\)\):",
     "    if False:", True),
    ("the summarise prompt starts telling the model what to preserve",
     "contextrot/harness.py",
     r'    "Summarize the following notes so that work can continue from the summary alone\. "',
     '    "Summarize the following notes, preserving every number, name and negation exactly. "',
     False),
    ("temperature is no longer zero, so the run stops being reproducible",
     "contextrot/harness.py", r'"temperature": 0', '"temperature": 0.8', False),

    # ---- the measurement
    ("the measurement replays the grades stored at run time instead of regrading",
     "scripts/measure.py",
     r'            step\["grades"\] = facts\.grade\(step\["text"\]\)', "            pass", False),
]


def run(command, cwd, timeout=STEP_TIMEOUT):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def fingerprint(tree: str) -> str | None:
    try:
        result = run([sys.executable, "scripts/measure.py", "--digest"], tree)
    except subprocess.TimeoutExpired:
        return DID_NOT_TERMINATE
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def tests_pass(tree: str) -> bool:
    try:
        result = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".",
                      "-q"], tree)
    except subprocess.TimeoutExpired:
        return False
    return result.returncode == 0


def copy_tree(destination: str) -> str:
    listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    os.makedirs(destination, exist_ok=True)
    for name in listed.stdout.split():
        source = os.path.join(ROOT, name)
        if not os.path.isfile(source):
            continue
        target = os.path.join(destination, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(source, target)
    return destination


def apply_sabotage(tree, relative, pattern, replacement) -> bool:
    path = os.path.join(tree, relative)
    if not os.path.isfile(path):
        return False
    with open(path, encoding="utf-8") as handle:
        original = handle.read()
    changed, count = re.subn(pattern, lambda _: replacement, original, count=1)
    if count == 0:
        return False
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(changed)
    return True


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="contextrot-sabotage-") as workspace:
        control = copy_tree(os.path.join(workspace, "a-differently-named-copy"))
        baseline = fingerprint(control)
        if baseline is None or baseline is DID_NOT_TERMINATE:
            print("FAIL the unmodified tree does not measure, so nothing below means anything")
            return 1
        second = fingerprint(copy_tree(os.path.join(workspace, "another-name-again")))
        if second != baseline:
            print(f"FAIL null control: two unmodified copies disagree\n  {baseline}\n  {second}")
            return 1
        print(f"null control: an unmodified copy fingerprints identically ({baseline[:16]})")

        if not tests_pass(control):
            print("FAIL the suite does not pass before anything is broken")
            return 1
        print("baseline: the suite passes before anything is broken\n")

        caught = 0
        failures = []
        for index, (name, path, pattern, replacement, dormant) in enumerate(SABOTAGES):
            tree = copy_tree(os.path.join(workspace, f"sabotage-{index}"))
            if not apply_sabotage(tree, path, pattern, replacement):
                failures.append((name, "gate 1", "the edit matched nothing, so nothing was tested"))
                print(f"  gate 1 FAIL  {name}")
                continue

            measured = fingerprint(tree)
            if measured is DID_NOT_TERMINATE:
                caught += 1
                print(f"  caught       {name} (the measurement did not terminate)")
                continue

            moved = measured != baseline
            if dormant:
                if moved:
                    failures.append((name, "gate 2",
                                     "a dormant guard was removed and the output moved"))
                    print(f"  gate 2 FAIL  {name} (dormant, but output moved)")
                    continue
            elif not moved:
                failures.append((name, "gate 2", "APPLIED but changed nothing measurable"))
                print(f"  gate 2 FAIL  {name} (output unchanged)")
                continue

            if tests_pass(tree):
                failures.append((name, "gate 3", "NOT CAUGHT, the suite passed on a broken tree"))
                print(f"  gate 3 FAIL  {name}")
                continue

            caught += 1
            print(f"  caught       {name}{' (dormant guard)' if dormant else ''}")

    total = len(SABOTAGES)
    dormant_count = sum(1 for row in SABOTAGES if row[4])
    print(f"\n{caught} of {total} sabotages caught ({dormant_count} scored as dormant guard code)")
    if failures:
        print("\nfailures:")
        for name, gate, why in failures:
            print(f"  {gate}  {name}: {why}")
        print("SABOTAGE SUITE FAILED")
        return 1
    print("SABOTAGE SUITE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
