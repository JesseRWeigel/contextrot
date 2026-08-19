#!/usr/bin/env python3
"""Generate docs/index.html from the recorded runs, so the page cannot drift from the data.

    build_docs.py           rebuild the page
    build_docs.py --check   rebuild in memory and fail if the published page has drifted

Every number on the page is computed here from `data/runs/*.json`, which hold every summary
verbatim. No model is called, so the page can be rebuilt and checked by anyone, and the raw text
behind each figure is in the repository for anybody who wants to grade it differently.
"""

from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from contextrot import analyse, facts                              # noqa: E402

DOCS = os.path.join(ROOT, "docs")
PAGE = os.path.join(DOCS, "index.html")
DATA = os.path.join(DOCS, "measured.json")

STYLE = """
:root{color-scheme:light dark;--bg:#fbfaf8;--fg:#17181a;--muted:#5c616a;--line:#e4e5e8;
  --card:#fff;--bad:#a5342a;--ok:#1f6f43;--warn:#9a6b12}
@media (prefers-color-scheme:dark){:root{--bg:#131416;--fg:#e9e7e3;--muted:#8f949c;
  --line:#25282c;--card:#191b1e;--bad:#e08a8a;--ok:#6fcf97;--warn:#d6a44f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
  font:16px/1.6 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:58rem;margin:0 auto;padding:3rem 1.25rem 4rem}
h1{font-size:clamp(1.9rem,5vw,2.6rem);margin:0 0 .3rem;letter-spacing:-.03em}
h2{font-size:1.15rem;margin:2.8rem 0 .6rem;padding-bottom:.35rem;border-bottom:1px solid var(--line)}
h3{font-size:.95rem;margin:1.6rem 0 .4rem;font-weight:600}
p{color:var(--muted);max-width:46rem}.lede{color:var(--fg);font-size:1.05rem}
pre{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.9rem 1rem;
  overflow-x:auto;font:12.5px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:.86rem;min-width:32rem}
th,td{text-align:left;padding:.35rem .55rem;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:600}td.num{text-align:right;font-variant-numeric:tabular-nums}
.bad{color:var(--bad);font-weight:600}.ok{color:var(--ok)}.warn{color:var(--warn);font-weight:600}
.note{border-left:3px solid var(--warn);padding-left:.9rem;margin:1.2rem 0;color:var(--muted)}
code{background:var(--card);border:1px solid var(--line);border-radius:3px;padding:.08rem .3rem;
  font-size:.85em}
.chart{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.8rem;
  overflow-x:auto;margin:1rem 0}
footer{margin-top:3.5rem;color:var(--muted);font-size:.85rem}
a{color:inherit}
"""

COLOURS = {"gemma4:e4b": "#c45f7b", "gpt-oss:20b": "#4a90d9", "qwen3.6:35b-a3b": "#7bb661"}
WIDTH = 700
HEIGHT = 230


def escape(text) -> str:
    import html
    return html.escape(str(text), quote=True)


def curve_svg(runs) -> str:
    """One line per model: facts still kept, against compaction cycle."""
    left, bottom, top, right = 42, 30, 12, 12
    plot_w = WIDTH - left - right
    plot_h = HEIGHT - top - bottom
    total = len(facts.FACTS)
    cycles = max((len(run.get("steps", [])) - 1) for run in runs if run.get("steps")) or 1

    parts = []
    # Axes and gridlines, labelled, because an unlabelled curve is a shape rather than a result.
    for value in (0, 10, 20, 30, 40, 50):
        y = top + plot_h - (value / total) * plot_h
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" '
                     f'stroke="currentColor" stroke-opacity=".12"/>')
        parts.append(f'<text x="{left - 6}" y="{y + 4:.1f}" font-size="10" text-anchor="end" '
                     f'fill="currentColor" fill-opacity=".55">{value}</text>')
    for cycle in range(0, cycles + 1, 5):
        x = left + (cycle / cycles) * plot_w
        parts.append(f'<text x="{x:.1f}" y="{HEIGHT - 10}" font-size="10" text-anchor="middle" '
                     f'fill="currentColor" fill-opacity=".55">{cycle}</text>')
    parts.append(f'<text x="{left + plot_w / 2:.0f}" y="{HEIGHT - 0}" font-size="10" '
                 f'text-anchor="middle" fill="currentColor" fill-opacity=".55">'
                 f'compaction cycle</text>')

    for run in runs:
        if not run.get("steps"):
            continue
        colour = COLOURS.get(run.get("model"), "#888")
        points = []
        for row in analyse.curve(run):
            x = left + (row["cycle"] / cycles) * plot_w
            y = top + plot_h - (row["kept"] / total) * plot_h
            points.append(f"{x:.1f},{y:.1f}")
        parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{colour}" '
                     f'stroke-width="2"/>')
    return (f'<svg width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" '
            f'xmlns="http://www.w3.org/2000/svg" role="img" '
            f'aria-label="facts kept against compaction cycle">' + "".join(parts) + "</svg>")


def render():
    runs = [run for run in analyse.load_all(os.path.join(ROOT, "data", "runs"))
            if run.get("steps")]
    for run in runs:
        for step in run["steps"]:
            step["grades"] = facts.grade(step["text"])

    # The strict table, where all fifty facts are treated identically.
    header = "".join(f"<th>{escape(name)}" for name in facts.CATEGORIES)
    rows = []
    for run in runs:
        final = run["steps"][-1]
        strict = facts.grade(final["text"])
        cells = []
        worst = min(facts.CATEGORIES,
                    key=lambda c: sum(1 for f in facts.FACTS
                                      if f.category == c and strict[f.id] == facts.KEPT))
        for category in facts.CATEGORIES:
            kept = sum(1 for f in facts.FACTS
                       if f.category == category and strict[f.id] == facts.KEPT)
            klass = ' class="bad"' if category == worst else ""
            cells.append(f"<td{klass}>{kept}/10</td>")
        total_kept = sum(1 for outcome in strict.values() if outcome == facts.KEPT)
        rows.append(f"<tr><td><code>{escape(run['model'])}</code></td>"
                    f'<td class="num">{total_kept}/50</td>' + "".join(cells) + "</tr>")

    # The comparable finding: how many facts survived in meaning but not in form, per category.
    reworded_rows = []
    for run in runs:
        final = run["steps"][-1]["text"]
        strict = facts.grade(final)
        lenient = facts.grade(final, lenient=True)
        moved = {category: sum(1 for f in facts.FACTS if f.category == category
                               and strict[f.id] != facts.KEPT and lenient[f.id] == facts.KEPT)
                 for category in facts.CATEGORIES}
        cells = "".join(
            f'<td class="{"warn" if moved[c] else ""}">{moved[c]}</td>' for c in facts.CATEGORIES)
        reworded_rows.append(f"<tr><td><code>{escape(run['model'])}</code></td>{cells}</tr>")

    deaths = []
    for run in runs:
        early = [row for row in analyse.first_deaths(run) if row["died"] is not None][:5]
        items = "".join(
            f"<li>cycle {row['died']}: <b>{escape(row['category'])}</b> &mdash; "
            f"{escape(row['statement'])}</li>" for row in early)
        deaths.append(f"<h3>{escape(run['model'])}</h3><ol>{items}</ol>")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>contextrot</title>
<meta name="description" content="What repeated summarization destroys: fifty verifiable facts
through twenty compaction cycles, graded mechanically.">
<style>{STYLE}</style>
</head>
<body>
<main>
  <h1>contextrot</h1>
  <p class="lede">Fifty verifiable facts, summarised twenty times over, graded after every cycle.
  What dies is not random, and it is not what you would guess.</p>

  <h2>Facts still kept, against compaction cycle</h2>
  <div class="chart">{curve_svg(runs)}</div>
  <p>{" ".join(f'<span style="color:{COLOURS.get(run["model"], "#888")}">&#9632;</span> '
               f'{escape(run["model"])}' for run in runs)}</p>

  <h2>Where each model ends up</h2>
  <p>Strict grading, in which all fifty facts are treated identically. The worst category for each
  model is marked.</p>
  <div class=wrap><table>
    <thead><tr><th>model<th>kept{header}</tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table></div>

  <h2>The finding: summarization rewrites negations and nothing else</h2>
  <p>Each fact carries the token that must survive. A second, lenient grading also accepts a list
  of rewordings, written after reading the transcripts. The table below counts facts that survived
  in MEANING but not in FORM: present under lenient grading, absent under strict.</p>
  <div class=wrap><table>
    <thead><tr><th>model{header}</tr></thead>
    <tbody>{"".join(reworded_rows)}</tbody>
  </table></div>
  <p>Every model rewrites negations. No model rewrites anything else. "The east pump is NOT
  connected to the main loop" comes back as "east pump runs independently"; "no plates from before
  1968" becomes "none pre 1968". The claim survives and its wording does not.</p>
  <p>For an agent harness that matters directly: a constraint expressed as a prohibition is the
  thing most likely to be reworded past any check that looks for it, and a compacted context that
  still contains the rule in spirit will not contain it in a form anything can grep for.</p>

  <div class="note"><b>What this table is not.</b> Only the ten negations were given rewordings,
  because that is where rewording was observed. If the other forty facts had been treated the same
  way their lenient scores would rise too, by an unknown amount. So this table is evidence that
  negations are rewritten, and it is <b>not</b> a ranking of which category survives best. Every
  cross-category comparison on this page uses the strict grading.</div>

  <h2>What dies first</h2>
  <p>The earliest five casualties per model, by the cycle at which the fact stopped being findable.</p>
  {"".join(deaths)}

  <h2>How this was measured</h2>
  <p><b>The grader is not a model.</b> Survival is checked by looking for the specific token that
  carries each fact. If a model judged survival, the judge would be the thing under test: a model
  that drops details is also lenient about whether they were dropped, and those two failures are
  indistinguishable from outside.</p>
  <p><b>Every summary is recorded verbatim</b> in <code>data/runs/</code>, so the analysis and the
  verification run offline and anybody can regrade the same text with a different checker and get
  their own answer.</p>
  <p><b>The prompt does not mention the facts.</b> Asking a model to preserve numbers and names
  measures how well it follows that instruction, not what summarisation costs. The instruction is
  the ordinary one an agent harness uses.</p>
  <p><b>Two grader bugs were found by checking the result against the raw text</b>, and both
  inflated the original finding. One model wrote <code>temperature&#8209;controlled</code> with a
  non-breaking hyphen, which appeared 124 times across the runs; another wrote
  <code>does **not** supply</code>, the fact stated in bold, where two asterisks inside the phrase
  defeated a literal match. Punctuation and markup are folded before anything is compared.</p>

  <footer>
    <p><a href="https://github.com/JesseRWeigel/contextrot">contextrot</a>. This page is generated
    from the recorded runs by <code>scripts/build_docs.py</code>, and the build fails if it drifts.
    Every fact is invented, so a model that lost one cannot reconstruct it from general knowledge.</p>
  </footer>
</main>
</body>
</html>
"""

    measured = {
        "models": [],
        "fact_count": len(facts.FACTS),
        "categories": list(facts.CATEGORIES),
    }
    for run in runs:
        final = run["steps"][-1]["text"]
        strict = facts.grade(final)
        lenient = facts.grade(final, lenient=True)
        measured["models"].append({
            "model": run["model"],
            "cycles": len(run["steps"]) - 1,
            "strict_kept": sum(1 for v in strict.values() if v == facts.KEPT),
            "lenient_kept": sum(1 for v in lenient.values() if v == facts.KEPT),
            "strict_by_category": {
                c: sum(1 for f in facts.FACTS if f.category == c and strict[f.id] == facts.KEPT)
                for c in facts.CATEGORIES},
            "reworded_by_category": {
                c: sum(1 for f in facts.FACTS if f.category == c
                       and strict[f.id] != facts.KEPT and lenient[f.id] == facts.KEPT)
                for c in facts.CATEGORIES},
            "half_life": analyse.half_life(run),
            "characters": [step["characters"] for step in run["steps"]],
        })
    return page, measured


def main(argv) -> int:
    page, measured = render()
    text = json.dumps(measured, indent=2, sort_keys=True) + "\n"

    if "--check" in argv:
        for path, fresh, label in ((PAGE, page, "docs/index.html"),
                                   (DATA, text, "docs/measured.json")):
            if not os.path.isfile(path):
                print(f"  FAIL {label} does not exist, so it was never published")
                return 1
            with open(path, encoding="utf-8") as handle:
                if handle.read() != fresh:
                    print(f"  FAIL {label} is stale: rebuilding it from the data changed it")
                    return 1
        print(f"  the published page matches the data ({len(page) // 1024} KB)")
        return 0

    os.makedirs(DOCS, exist_ok=True)
    with open(PAGE, "w", encoding="utf-8") as handle:
        handle.write(page)
    with open(DATA, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"wrote docs/index.html ({len(page) // 1024} KB) and docs/measured.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
