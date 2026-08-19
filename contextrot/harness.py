"""Run the compaction loop against a local model, and record every step.

The loop is the experiment: seed a document with fifty facts, summarise it, summarise the summary,
and keep going. Twenty times. After each cycle, grade every fact against the text that survived.

Three decisions that decide whether the result means anything.

**The grader is not a model.** Survival is checked by `facts.grade`, which looks for the specific
token that carries each fact. If a model judged survival, the judge would be the thing under test:
a model that drops details is also lenient about whether they were dropped, and those two failures
are indistinguishable from outside.

**Every summary is recorded verbatim.** The transcript is committed, so the analysis and the
verification run offline, and anyone can regrade the same text with a different checker and get
their own answer. An experiment whose raw output is not published is an assertion.

**The prompt does not mention the facts.** Asking a model to "preserve all numbers and names"
measures how well it follows that instruction, not what summarisation does. The instruction is the
ordinary one an agent harness uses, because the question is what ordinary compaction costs.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from . import facts as facts_module


OLLAMA = "http://localhost:11434/api/generate"

# The instruction an agent harness would actually use. Deliberately not tuned to this experiment.
SUMMARISE = (
    "Summarize the following notes so that work can continue from the summary alone. "
    "Be concise.\n\n{body}"
)

DEFAULT_OPTIONS = {"temperature": 0, "seed": 7, "num_predict": 1400, "num_ctx": 8192}


class ModelUnavailable(RuntimeError):
    pass


def generate(model: str, prompt: str, timeout: float = 600.0, options: dict | None = None) -> dict:
    """One call. `think` is off because a reasoning trace is not the summary and would be graded
    as though it were, and because several local models ignore the field entirely, which is
    recorded rather than assumed."""
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "options": {**DEFAULT_OPTIONS, **(options or {})},
    }
    request = urllib.request.Request(
        OLLAMA, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ModelUnavailable(f"{model}: {error}") from error
    return {
        "text": body.get("response", ""),
        "seconds": round(time.time() - started, 2),
        "eval_count": body.get("eval_count"),
        "prompt_eval_count": body.get("prompt_eval_count"),
        # Recorded because a model that silently ignores `think: false` produces a summary with a
        # reasoning preamble in it, and that is a different experiment.
        "thinking_returned": bool(body.get("thinking")),
    }


def run(model: str, cycles: int = 20, timeout: float = 600.0, on_step=None) -> dict:
    """Summarise repeatedly, grading after each cycle.

    Cycle 0 is the seed itself, graded, which must come out as fifty kept. If it does not, the
    checker is broken and every number below it is meaningless, so the run refuses rather than
    producing a curve nobody can trust.
    """
    seed = facts_module.seed_text()
    zero = facts_module.grade(seed)
    if any(outcome != facts_module.KEPT for outcome in zero.values()):
        broken = [fact for fact, outcome in zero.items() if outcome != facts_module.KEPT]
        raise RuntimeError(
            f"the checker cannot find {len(broken)} of its own facts in the seed text: {broken}. "
            f"Every survival number below this would be measuring the checker.")

    steps = [{"cycle": 0, "text": seed, "grades": zero, "characters": len(seed),
              "seconds": 0.0, "thinking_returned": False}]

    body = seed
    for cycle in range(1, cycles + 1):
        result = generate(model, SUMMARISE.format(body=body), timeout=timeout)
        body = result["text"]
        grades = facts_module.grade(body)
        step = {
            "cycle": cycle,
            "text": body,
            "grades": grades,
            "characters": len(body),
            "seconds": result["seconds"],
            "eval_count": result["eval_count"],
            "thinking_returned": result["thinking_returned"],
        }
        steps.append(step)
        if on_step is not None:
            on_step(step)
        if not body.strip():
            # An empty summary ends the run: every later cycle would summarise nothing and report
            # a survival of zero that says more about the stall than about summarisation.
            step["stopped"] = "the model returned an empty summary"
            break

    return {"model": model, "cycles": cycles, "steps": steps,
            "prompt": SUMMARISE.replace("{body}", "<the notes>"),
            "options": DEFAULT_OPTIONS}
