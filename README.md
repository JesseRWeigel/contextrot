# contextrot

What repeated summarization destroys. Fifty verifiable facts, summarised twenty times over, graded
mechanically after every cycle.

Catalog task: `EVAL-031`. One of a public catalog of build ideas:
https://github.com/JesseRWeigel/722-things-to-build

**[The curves, and what dies first →](https://jesserweigel.github.io/contextrot/)**

Python 3.10 or later. Standard library only. Verifying it needs no model server: the experiment ran
once and every summary it produced is committed.

## What it found

Three local models, twenty compaction cycles each, fifty facts in five equal categories:

| model | kept | number | name | negation | conditional | constraint |
|---|---|---|---|---|---|---|
| `gemma4:e4b` | 26/50 | 5/10 | 9/10 | **1/10** | 5/10 | 6/10 |
| `gpt-oss:20b` | 40/50 | 8/10 | 10/10 | **6/10** | 8/10 | 8/10 |
| `qwen3.6:35b-a3b` | 35/50 | 9/10 | 8/10 | **2/10** | 8/10 | 8/10 |

**Negations are the worst category in every model**, by a wide margin over the next worst. Names
are the best in two of three: a proper noun survives twenty rounds of summarising, and "the east
pump is NOT connected to the main loop" does not.

The sharper result is what happens when the grading is loosened. Each fact carries the token that
must survive; a second, lenient grading also accepts a list of rewordings. Counting facts that
survived in **meaning** but not in **form**:

| model | number | name | negation | conditional | constraint |
|---|---|---|---|---|---|
| `gemma4:e4b` | 0 | 0 | **4** | 0 | 0 |
| `gpt-oss:20b` | 0 | 0 | **3** | 0 | 0 |
| `qwen3.6:35b-a3b` | 0 | 0 | **2** | 0 | 0 |

**Every model rewrites negations. No model rewrites anything else.** "The east pump is NOT
connected to the main loop" comes back as "east pump runs independently". "No plates from before
1968" becomes "none pre 1968". The claim survives and its wording does not.

For an agent harness that matters directly. A constraint expressed as a prohibition is the thing
most likely to be reworded past any check that looks for it, so a compacted context can still
contain the rule in spirit while containing nothing that a grep, a guard or a second model
scanning for "must not" will find.

> **What that second table is not.** Only the ten negations were given rewordings, because that is
> where rewording was observed. If the other forty facts had been treated the same way their
> lenient scores would rise too, by an unknown amount. So it is evidence that negations are
> rewritten, and it is **not** a ranking of which category survives best. Every cross-category
> comparison uses the strict grading, where all fifty facts are treated identically.

## How it was measured

**The grader is not a model.** Survival is checked by looking for the specific token that carries
each fact. If a model judged survival, the judge would be the thing under test: a model that drops
details is also lenient about whether they were dropped, and those two failures are
indistinguishable from outside.

**Three outcomes, not two.** A fact is kept, lost, or **corrupted** — present and wrong. Two
outcomes would fold the last into one of the others, and corruption is the one that matters most:
a lost fact leaves a hole somebody may notice, and a corrupted fact reads as knowledge.

**The prompt does not mention the facts.** Asking a model to preserve every number and name
measures how well it follows that instruction, not what summarisation costs. The instruction is the
ordinary one an agent harness uses. `verify.sh` fails if the prompt starts naming what to keep.

**The facts are invented.** A model that lost one must not be able to reconstruct it from general
knowledge, or the experiment measures recall of the world rather than survival of the text.

**Every summary is committed** in `data/runs/`, so the analysis and the whole verification run
offline, and anyone can regrade the same text with a different checker and get their own answer.

## Two grader bugs, both found by checking the result against the raw text

The first version of this produced a cleaner headline than the true one, and both reasons were
mine rather than the models'.

**A non-breaking hyphen.** One model wrote `temperature‑controlled` with U+2011, which appears 124
times across the runs. The fact was scored lost every time. It had survived.

**Markdown emphasis inside the phrase.** Another wrote `does **not** supply the northern grid` —
the fact, stated, in bold. Two asterisks defeated a literal match.

Fixing both moved `gpt-oss:20b` from 36 to 40 facts kept. Punctuation, markup and LaTeX are folded
before anything is compared, and a test holds each case.

A third came from the seed self-check: `countersign` requires a word boundary that `countersigned`
fails, so one fact was scored **corrupted in the text that states it**. Every run now begins by
grading the seed and refuses to continue unless all fifty are found, because a grader that cannot
find a fact in its own source text makes every survival figure a measurement of the grader.

## Verifying it

```
bash scripts/verify.sh
```

No network, no model server, 31 unit tests.

- **A sabotage suite** of 17 attacks under three gates: each must apply, must move the measured
  fingerprint, and must then be caught. Two are dormant guards, which invert gate 2. A null control
  copies the tree into a differently named directory and requires an identical fingerprint.
- **The seed self-check**, run before every experiment and again in verify.
- **A check that the lenient caveat is still true**: if any category other than negations gains
  rewordings, verify fails so the caveat gets rewritten rather than silently becoming wrong.

One sabotage was removed rather than closed, with the reason kept: sorting deaths by
`(died is None, died or 0, id)` and by `(died or 999, id)` is the same ordering for any run shorter
than 999 cycles, so no measurement could move and no test could catch it.

## Status

`bash scripts/verify.sh`, exit code 0. Pasted whole, from the run that produced it:

```text
== 1. python, standard library only, and no model server needed
   python 3.12.3, standard library only, offline
   PASS

== 2. unit tests
----------------------------------------------------------------------
Ran 31 tests in 0.568s

OK
   PASS

== 3. the test count claimed in the README is the count that exists
   README says 31 unit tests and the runner ran 31
   PASS

== 4. the grader can find every one of its own facts in the seed
   all 50 facts found in the seed, and all 50 lost in an empty summary
   PASS

== 5. the measurement is deterministic and does not track the working directory
   FINGERPRINT b6e151dfa1d64b3a4ada1a6865e3780967c62248af9368a294015d870329a223
   identical across two runs and from a copy under a different name
   PASS

== 6. sabotage suite, three gates and a null control
17 of 17 sabotages caught (2 scored as dormant guard code)
SABOTAGE SUITE PASSED
   PASS

== 7. privacy scan over the committed transcripts
  positive control: the scanner catches all 4 planted values
  negative control: the scanner stays quiet on clean text
  read 21 tracked files, 3 of them recorded transcripts
  no key, hostname, home path, user path or build path in anything committed
PRIVACY SCAN PASSED
   PASS

== 8. the published page is not stale
  the published page matches the data (11 KB)
   PASS

== 9. every recorded run starts complete and then actually loses facts
   gemma4:e4b           50 -> 26 kept over 20 cycles
   gpt-oss:20b          50 -> 40 kept over 20 cycles
   qwen3.6:35b-a3b      50 -> 35 kept over 20 cycles
   PASS

== 10. the lenient grading is only claimed for the category that carries rewordings
   rewordings exist only for negations, and none of them rescues a contradiction
   PASS

== 11. the prompt does not coach the model, and sampling is deterministic
   the prompt coaches nothing, temperature 0, seed 7
   PASS

== 12. the README is finished and carries this script's own success line
   9230 chars, 0 problem(s)
   PASS

== 13. verify did not modify the tree it was verifying
   21 tracked files unchanged
   PASS

VERIFY PASSED: contextrot, 13 of 13 steps
```

## Unfinished

- **Three models, one family of harness.** All three are local models served by Ollama. Nothing
  here says whether a frontier model behaves the same way, and the obvious guess is that it loses
  less and rewrites negations just as readily.
- **One seed document.** Fifty facts stated plainly in one briefing. A real conversation interleaves
  facts with work, and interleaving may well protect or destroy them differently.
- **One summarization prompt.** The result is what that instruction costs. A harness that summarises
  differently gets a different curve, and the size of that difference is unmeasured.
- **The rewording list is an upper bound built by reading the transcripts.** It is tuning, stated
  as such. A pre-registered list, written before seeing any output, would be stronger and does not
  exist here.
- **No test of whether a model can still ACT on a surviving fact.** Survival is measured in the
  text, not in behaviour, and a fact present in a summary may still fail to change what the model
  does.

## License

MIT.
