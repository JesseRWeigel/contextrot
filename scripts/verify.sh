#!/usr/bin/env bash
# The verify command. Its exit code is the result.
#
# NOTHING HERE CALLS A MODEL. The experiment ran once, and every summary it produced is committed
# in data/runs/. Everything below reads those files. That split is what makes the result checkable:
# an experiment whose numbers can only be reproduced by re-running inference is one nobody will
# re-run, and its published figures cannot be checked by anybody who reads them.
#
# Standard library only, no network, no install. A missing dependency is a FAILURE and never a
# skip, because a skipped check and a passing check look identical in a log a week later.
#
# The tree is digested before and after. A verify run that edits the repository can pass on a later
# run for reasons an earlier run created, which is indistinguishable from working.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

STEP=0
FAILED=0
step() { STEP=$((STEP + 1)); printf '\n== %d. %s\n' "$STEP" "$1"; }
check() {
  if [ "$1" -eq 0 ]; then printf '   PASS\n'
  else printf '   FAIL (exit %d)\n' "$1"; FAILED=$((FAILED + 1)); fi
}

DIGEST=$(cat <<'EOF'
import hashlib, os, subprocess
out = subprocess.run(["git", "ls-files"], capture_output=True, text=True)
digest = hashlib.sha256()
for name in sorted(out.stdout.split()):
    if os.path.exists(name):
        with open(name, "rb") as handle:
            digest.update(name.encode()); digest.update(handle.read())
print(digest.hexdigest())
EOF
)

step "python, standard library only, and no model server needed"
PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then
  printf '   FAIL no python3 on PATH. Install python 3.10 or later; every check below needs it.\n'
  exit 1
fi
"$PY" - <<'EOF'
import sys
if sys.version_info < (3, 10):
    print(f"   FAIL python {sys.version.split()[0]}; this needs 3.10 or later")
    raise SystemExit(1)
import contextrot.analyse, contextrot.facts                      # noqa: F401
print(f"   python {sys.version.split()[0]}, standard library only, offline")
EOF
check $?

BEFORE="$("$PY" -c "$DIGEST")"

step "unit tests"
"$PY" -m unittest discover -s tests -t . 2>&1 | tail -4
check "${PIPESTATUS[0]}"

step "the test count claimed in the README is the count that exists"
"$PY" - <<'EOF'
import re, subprocess, sys
out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                     capture_output=True, text=True)
ran = int(re.search(r"^Ran (\d+) tests", out.stderr, re.M).group(1))
claimed = [int(n) for n in re.findall(r"Ran (\d+) tests", open("README.md", encoding="utf-8").read())]
if not claimed:
    print("   FAIL the README pastes no test count, so it cannot be checked"); raise SystemExit(1)
if ran not in claimed:
    print(f"   FAIL the README claims {claimed} tests and the runner ran {ran}"); raise SystemExit(1)
print(f"   README says {ran} unit tests and the runner ran {ran}")
EOF
check $?

step "the grader can find every one of its own facts in the seed"
"$PY" - <<'EOF'
import sys
sys.path.insert(0, ".")
from contextrot import facts
grades = facts.grade(facts.seed_text())
broken = {name: outcome for name, outcome in grades.items() if outcome != facts.KEPT}
if broken:
    print(f"   FAIL the grader cannot find {len(broken)} of its own facts: {sorted(broken)}")
    print("   every survival figure would be measuring the grader rather than the model")
    raise SystemExit(1)
# And it must be able to fail, or finding everything proves nothing.
if set(facts.grade("").values()) != {facts.LOST}:
    print("   FAIL the grader does not lose everything in an empty summary")
    raise SystemExit(1)
print(f"   all {len(facts.FACTS)} facts found in the seed, and all {len(facts.FACTS)} lost in an "
      f"empty summary")
EOF
check $?

step "the measurement is deterministic and does not track the working directory"
"$PY" - <<'EOF'
import os, shutil, subprocess, sys, tempfile
root = os.getcwd()
def run(cwd):
    out = subprocess.run([sys.executable, os.path.join("scripts", "measure.py"), "--digest"],
                         cwd=cwd, capture_output=True, text=True, timeout=900)
    if out.returncode != 0:
        print(f"   FAIL measure.py exited {out.returncode}\n{out.stderr[-600:]}"); raise SystemExit(1)
    return out.stdout.strip()
first = run(root)
if run(root) != first:
    print("   FAIL two runs in the same directory disagree"); raise SystemExit(1)
# A DIFFERENTLY NAMED directory. A copy whose last component matched would hide the very bug this
# looks for, and the sabotage suite's null control depends on this holding.
with tempfile.TemporaryDirectory(prefix="contextrot-elsewhere-") as tmp:
    elsewhere = os.path.join(tmp, "a-different-name")
    shutil.copytree(root, elsewhere, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    if run(elsewhere) != first:
        print("   FAIL the measurement changes when the tree moves, so it reads outside itself")
        raise SystemExit(1)
print(f"   FINGERPRINT {first}")
print("   identical across two runs and from a copy under a different name")
EOF
check $?

step "sabotage suite, three gates and a null control"
SAB="$(mktemp)"
timeout 3600 "$PY" scripts/sabotage.py > "$SAB" 2>&1
SAB_EXIT=$?
# Every failure line plus the tally, never a fixed-size tail: a tail shorter than the failure list
# reports fewer problems than the suite found, which a verify step must never do.
grep -E "^ *(gate [0-9] FAIL|FAIL|[0-9]+ of [0-9]+|SABOTAGE SUITE)" "$SAB" || tail -4 "$SAB"
rm -f "$SAB"
check "$SAB_EXIT"

step "privacy scan over the committed transcripts"
"$PY" scripts/privacy_scan.py 2>&1 | tail -8
check "${PIPESTATUS[0]}"

step "the published page is not stale"
"$PY" scripts/build_docs.py --check 2>&1 | tail -3
check "${PIPESTATUS[0]}"

step "every recorded run starts complete and then actually loses facts"
"$PY" - <<'EOF'
import sys
sys.path.insert(0, ".")
from contextrot import analyse, facts
runs = [run for run in analyse.load_all("data/runs") if run.get("steps")]
if not runs:
    print("   FAIL no recorded run, so there is nothing to verify"); raise SystemExit(1)
problems = 0
for run in runs:
    for step in run["steps"]:
        step["grades"] = facts.grade(step["text"])
    curve = analyse.curve(run)
    if curve[0]["kept"] != len(facts.FACTS):
        print(f"   FAIL {run['model']} does not start from a complete seed"); problems += 1
    if curve[-1]["kept"] >= curve[0]["kept"]:
        print(f"   FAIL {run['model']} lost nothing across the whole run"); problems += 1
    print(f"   {run['model']:20} {curve[0]['kept']} -> {curve[-1]['kept']} kept over "
          f"{curve[-1]['cycle']} cycles")
raise SystemExit(1 if problems else 0)
EOF
check $?

step "the lenient grading is only claimed for the category that carries rewordings"
"$PY" - <<'EOF'
import sys
sys.path.insert(0, ".")
from contextrot import facts
# The methodological limit, checked rather than only written down. If another category gains
# rewordings, the caveat on the page becomes wrong and this fails so it gets rewritten.
carrying = sorted({fact.category for fact in facts.FACTS if fact.also})
if carrying != [facts.NEGATION]:
    print(f"   FAIL rewordings now exist for {carrying}, so the page's caveat is out of date")
    raise SystemExit(1)
# And leniency must never rescue a contradiction, or the upper bound is worthless.
pump = [fact for fact in facts.FACTS if fact.id == "g01"][0]
if pump.check("The east pump is connected to the main loop.", lenient=True) != facts.CORRUPTED:
    print("   FAIL lenient grading accepted a statement that says the opposite")
    raise SystemExit(1)
print("   rewordings exist only for negations, and none of them rescues a contradiction")
EOF
check $?

step "the prompt does not coach the model, and sampling is deterministic"
"$PY" - <<'EOF'
import sys
sys.path.insert(0, ".")
from contextrot import harness
prompt = harness.SUMMARISE.lower()
banned = [word for word in ("number", "negation", "name", "preserve", "verbatim", "exactly")
          if word in prompt]
if banned:
    print(f"   FAIL the prompt mentions {banned}, so it measures instruction following")
    raise SystemExit(1)
if harness.DEFAULT_OPTIONS.get("temperature") != 0:
    print("   FAIL sampling is not deterministic, so no transcript can be reproduced")
    raise SystemExit(1)
print(f"   the prompt coaches nothing, temperature 0, seed {harness.DEFAULT_OPTIONS.get('seed')}")
EOF
check $?

step "the README is finished and carries this script's own success line"
"$PY" - <<'EOF'
import re, sys
text = open("README.md", encoding="utf-8").read()
prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
problems = []
for marker in ("TODO", "NOT YET VERIFIED", "Everything."):
    if marker in prose:
        problems.append(f"the README still contains the scaffold marker {marker!r}")
for heading in ("## Status", "## Unfinished"):
    if heading not in text:
        problems.append(f"no {heading} section")
if "VERIFY PASSED: contextrot" not in text:
    problems.append("the Status section does not carry this script's success line")
print(f"   {len(text)} chars, {len(problems)} problem(s)")
for message in problems:
    print(f"   {message}")
sys.exit(1 if problems else 0)
EOF
check $?

step "verify did not modify the tree it was verifying"
AFTER="$("$PY" -c "$DIGEST")"
if [ "$BEFORE" = "$AFTER" ]; then
  printf '   %s tracked files unchanged\n' "$(git ls-files | wc -l)"; check 0
else
  printf '   the tree changed during verification\n     before %s\n     after  %s\n' "$BEFORE" "$AFTER"
  check 1
fi

printf '\n'
if [ "$FAILED" -eq 0 ]; then
  printf 'VERIFY PASSED: contextrot, %d of %d steps\n' "$STEP" "$STEP"; exit 0
fi
printf 'VERIFY FAILED: contextrot, %d of %d steps failed\n' "$FAILED" "$STEP"
exit 1
