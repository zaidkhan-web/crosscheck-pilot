"""Combine verify.csv and labels.csv into results/summary.md.

    python -m pilot.summarize
"""
import csv
from collections import Counter, defaultdict

from .common import RESULTS_DIR


def read(name):
    p = RESULTS_DIR / name
    if not p.exists():
        return []
    with p.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "–"


def main():
    ver = read("verify.csv")
    labels = read("labels.csv")
    if not ver:
        print("results/verify.csv is empty; run python -m pilot.verify first.")
        return

    # A task is usable only if the human reference passes the checks.
    ok_tasks = {r["task"] for r in ver if r["solution"] == "reference" and r["passed"] == "1"}
    bad = sorted({r["task"] for r in ver} - ok_tasks)
    models = defaultdict(list)
    for r in ver:
        if r["solution"] != "reference" and r["task"] in ok_tasks:
            models[r["solution"]].append(r)

    lines = ["# Pilot results", "",
             f"Usable tasks: **{len(ok_tasks)}** (human reference passes all checks)."]
    if bad:
        lines.append(f"Excluded (reference itself fails the checks): {', '.join(bad)}.")
    lines += ["", "## Automatic checks", "",
              "| Model | Tasks | Passed checks | Did not touch a needed layer | Failures with errors in files the model did not edit |",
              "|---|---|---|---|---|"]
    tot_fail = tot_else = 0
    for m, rs in sorted(models.items()):
        n = len(rs)
        passed = sum(r["passed"] == "1" for r in rs)
        missing = sum(bool(r["layers_missing"]) for r in rs)
        fails = [r for r in rs if r["passed"] != "1"]
        elsewhere = sum(int(r["errors_elsewhere"]) > 0 for r in fails)
        tot_fail += len(fails)
        tot_else += elsewhere
        lines.append(f"| {m} | {n} | {passed} ({pct(passed, n)}) | {missing} ({pct(missing, n)}) | "
                     f"{elsewhere} of {len(fails)} ({pct(elsewhere, len(fails))}) |")

    labels = [l for l in labels if l["task"] in ok_tasks]
    if labels:
        failed = {(l["task"], l["solution"]) for l in labels}
        cross = {(l["task"], l["solution"]) for l in labels if l["cross_layer"].strip().lower() in ("y", "yes", "1")}
        codes = Counter(l["code"] for l in labels)
        cross_codes = Counter(l["code"] for l in labels if (l["task"], l["solution"]) in cross
                              and l["cross_layer"].strip().lower() in ("y", "yes", "1"))
        lines += ["", "## Manual labels", "",
                  f"Labelled failed solutions: **{len(failed)}**; with at least one cross-layer error: "
                  f"**{len(cross)} ({pct(len(cross), len(failed))})**.", "",
                  "| Error type | Count |", "|---|---|"]
        lines += [f"| {c} | {n} |" for c, n in codes.most_common()]
        top = cross_codes.most_common(1)[0][0] if cross_codes else "–"
        repos = len({t.rsplit('-', 1)[0] for t in ok_tasks})
        lines += ["", "## Sentence for your CV / proposal (check the numbers before using)", "",
                  f"> In a pilot on {len(ok_tasks)} multi-layer pull requests from {repos} open-source "
                  f"TypeScript web applications, {len(models)} LLMs were asked to re-implement each feature; "
                  f"{pct(len(cross), len(failed))} of failed attempts broke consistency between layers, "
                  f"most often `{top}`."]
    else:
        lines += ["", f"No manual labels yet. Automatic signal so far: {tot_else} of {tot_fail} failed "
                  "solutions had new errors in files the model did not edit.",
                  "Label failures in results/labels.csv (see taxonomy.md), then run this again."]

    out = RESULTS_DIR / "summary.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf8")
    print("\n".join(lines))
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
