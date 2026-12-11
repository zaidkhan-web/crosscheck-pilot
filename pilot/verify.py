"""Apply each solution to a checkout and run the repo's checks (prisma, tsc, ...).

For every task it checks three kinds of solution:
  base       the code before the change (to know which errors already existed)
  reference  the human's merged change
  <model>    every LLM response in results/runs/<task>/

Only errors that are NEW compared with base count. Each new error is tagged
with its layer and whether it is in a file the solution edited or somewhere
else; errors "elsewhere" are a strong sign that layers no longer fit together.

    python -m pilot.verify                 # all tasks
    python -m pilot.verify umami-1234      # one task
"""
import csv
import hashlib
import json
import re
import sys

from .common import REPOS_DIR, RESULTS_DIR, TASKS_DIR, WORK_DIR, git, layer_of, repo_cfg, run

RUNS = RESULTS_DIR / "runs"
TSC_RX = re.compile(r"^(.+?)\((\d+),(\d+)\): error (TS\d+): (.*)$", re.M)
LOCKS = ("pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lockb")


def checkout(repo):
    """A worktree of the mining clone, reused across tasks of the same repo."""
    wt = WORK_DIR / repo
    if not wt.exists():
        git(["worktree", "add", "--detach", str(wt)], cwd=REPOS_DIR / repo)
    return wt


def reset(wt, sha):
    git(["checkout", "--force", "--detach", sha], cwd=wt)
    git(["clean", "-fdq"], cwd=wt)          # keeps ignored files such as node_modules


def ensure_install(wt, cfg):
    h = hashlib.sha1()
    for name in LOCKS + ("package.json",):
        p = wt / name
        if p.exists():
            h.update(p.read_bytes())
    stamp = WORK_DIR / f"{cfg['name']}.installed"
    if stamp.exists() and stamp.read_text() == h.hexdigest():
        return
    print("    installing dependencies (first time for this lockfile, can take several minutes) ...")
    code, out = run(cfg["install"], cwd=wt, check=False, timeout=3600)
    if code != 0:
        raise RuntimeError(f"install failed:\n{out[-2000:]}")
    stamp.write_text(h.hexdigest())


def checks(wt, cfg):
    """Run every check. Returns {check: {"exit": n, "errors": [...]}}."""
    res = {}
    for name, cmd in cfg["checks"].items():
        code, out = run(cmd, cwd=wt, check=False, timeout=1800)
        errs = [{"file": m.group(1).replace("\\", "/"), "code": m.group(4), "msg": m.group(5).strip()}
                for m in TSC_RX.finditer(out)]
        if code != 0 and not errs:   # non-tsc failure (e.g. invalid Prisma schema)
            errs = [{"file": "", "code": f"{name}-failed", "msg": out.strip()[-400:]}]
        res[name] = {"exit": code, "errors": errs}
    return res


def apply_model(wt, run_dir):
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf8"))
    text = (run_dir / "response.md").read_text(encoding="utf8")
    from .run_llm import parse
    files, deleted = parse(text)
    for f, content in files.items():
        p = (wt / f).resolve()
        if not str(p).startswith(str(wt.resolve())):   # ignore paths outside the repo
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf8")
    for f in deleted:
        p = wt / f
        if p.exists():
            p.unlink()
    return sorted(files) + deleted, meta


def new_errors(result, baseline, edited):
    base = {(e["file"], e["code"], e["msg"]) for r in baseline.values() for e in r["errors"]}
    out = []
    for check, r in result.items():
        for e in r["errors"]:
            if (e["file"], e["code"], e["msg"]) in base:
                continue
            f = e["file"]
            out.append({**e, "check": check, "layer": layer_of(f) or "other",
                        "where": "edited" if any(f.endswith(x) or x.endswith(f) for x in edited) else "elsewhere"})
    return out


def verify(tid):
    task = json.loads((TASKS_DIR / tid / "task.json").read_text(encoding="utf8"))
    cfg = repo_cfg(task["repo"])
    wt = checkout(task["repo"])
    print(f"{tid}")
    rows = []

    reset(wt, task["base"])
    ensure_install(wt, cfg)
    print("    base ...", flush=True)
    baseline = checks(wt, cfg)

    variants = [("reference", None)]
    if (RUNS / tid).exists():
        variants += [(d.name, d) for d in sorted((RUNS / tid).iterdir()) if (d / "response.md").exists()]

    for name, run_dir in variants:
        reset(wt, task["base"])
        if run_dir is None:
            git(["checkout", task["ref"], "--", "."], cwd=wt)
            for f in task["deleted_files"]:
                (wt / f).unlink(missing_ok=True)
            edited = task["files"]
        else:
            edited, _ = apply_model(wt, run_dir)
        print(f"    {name} ...", flush=True)
        res = checks(wt, cfg)
        errs = new_errors(res, baseline, edited)
        missing_layers = sorted(set(task["layers"]) - {layer_of(f) for f in edited if layer_of(f)})
        row = {
            "task": tid, "solution": name, "files_edited": len(edited),
            "layers_edited": "+".join(sorted({layer_of(f) for f in edited if layer_of(f)})),
            "layers_missing": "+".join(missing_layers),
            "new_errors": len(errs),
            "errors_elsewhere": sum(e["where"] == "elsewhere" for e in errs),
            "passed": int(not errs),
        }
        rows.append(row)
        print(f"      new errors: {row['new_errors']} ({row['errors_elsewhere']} in files it did not edit)"
              + (f"; did not touch layer(s): {row['layers_missing']}" if missing_layers else ""))
        out = RESULTS_DIR / "verify" / tid
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{name}.json").write_text(json.dumps({**row, "errors": errs}, indent=2), encoding="utf8")

    reset(wt, task["base"])
    return rows


def main(ids):
    tasks = ids or sorted(p.name for p in TASKS_DIR.iterdir() if (p / "task.json").exists())
    rows = []
    for tid in tasks:
        try:
            rows += verify(tid)
        except Exception as e:
            print(f"  {tid} failed: {e}")
    if not rows:
        return
    path = RESULTS_DIR / "verify.csv"
    old = []
    if path.exists():
        with path.open(encoding="utf8") as f:
            old = [r for r in csv.DictReader(f) if r["task"] not in tasks]
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(old + rows)
    print(f"\nWrote {path}. Next: label failures in results/labels.csv, then python -m pilot.summarize")


if __name__ == "__main__":
    main(sys.argv[1:])
