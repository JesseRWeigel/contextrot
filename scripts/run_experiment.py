#!/usr/bin/env python3
"""Run the compaction experiment and write the transcripts.

    run_experiment.py [--cycles N] [--models a,b,c]

This is the ONLY part that needs a model server, and it is deliberately separate from everything
else. It runs once, writes `data/runs/<model>.json` holding every summary verbatim, and after that
the analysis, the page and the whole verification run offline against those files.

That split is what makes the result checkable. An experiment whose numbers can only be reproduced
by re-running inference is an experiment nobody will re-run, and its published figures cannot be
checked by anybody who reads them. Committing the raw text means the grader can be replaced and
the same transcripts regraded to a different answer.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from contextrot import facts, harness                              # noqa: E402

OUT = os.path.join(ROOT, "data", "runs")

DEFAULT_MODELS = ["qwen3.6:35b-a3b", "gemma4:e4b", "gpt-oss:20b"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cycles", type=int, default=20)
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--timeout", type=float, default=900.0)
    args = parser.parse_args(argv)

    os.makedirs(OUT, exist_ok=True)
    models = [name.strip() for name in args.models.split(",") if name.strip()]

    for model in models:
        safe = model.replace(":", "_").replace("/", "_")
        path = os.path.join(OUT, f"{safe}.json")
        print(f"=== {model} ===", flush=True)
        started = time.time()

        def show(step):
            counts = collections.Counter(step["grades"].values())
            print(f"  cycle {step['cycle']:>2}  {step['characters']:>6} chars  "
                  f"{step['seconds']:>6.1f}s  kept {counts['kept']:>2}  lost {counts['lost']:>2}  "
                  f"corrupted {counts['corrupted']:>2}", flush=True)

        try:
            result = harness.run(model, cycles=args.cycles, timeout=args.timeout, on_step=show)
        except harness.ModelUnavailable as error:
            # Recorded, not skipped. A model that could not be reached is a hole in the comparison
            # and the page has to say so rather than showing a table with one fewer column.
            print(f"  UNAVAILABLE: {error}", flush=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"model": model, "unavailable": str(error), "steps": []}, handle,
                          indent=2)
            continue

        result["wall_seconds"] = round(time.time() - started, 1)
        result["fact_count"] = len(facts.FACTS)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2, ensure_ascii=False)
        print(f"  wrote {os.path.relpath(path, ROOT)} in {result['wall_seconds']}s", flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
