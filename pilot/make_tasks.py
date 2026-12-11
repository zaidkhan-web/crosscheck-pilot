"""Turn the rows marked 'y' in results/candidates.csv into task folders.

Each task folder (tasks/<repo>-<pr>/) gets:
  task.json      repo, base/ref commits, feature request, files and layers
  reference.diff the merged change (the human solution)
  context/       the files the human changed, as they were BEFORE the change

    python -m pilot.make_tasks

Set GITHUB_TOKEN (optional) to avoid the 60 requests/hour limit when the
script downloads PR descriptions.
"""
import csv
import json
import os
import re
import urllib.request

from .common import REPOS_DIR, RESULTS_DIR, TASKS_DIR, git, layer_of, layers_of, repo_cfg


def pr_text(github, pr):
    """Title and body of a PR from the GitHub API, or None."""
    req = urllib.request.Request(f"https://api.github.com/repos/{github}/pulls/{pr}",
                                 headers={"Accept": "application/vnd.github+json",
                                          "User-Agent": "crosscheck-pilot"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except Exception as e:  # network error, rate limit, deleted PR
        print(f"  could not fetch PR #{pr}: {e}")
        return None
    body = data.get("body") or ""
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)                 # template comments
    body = re.sub(r"!\[[^\]]*\]\([^)]*\)|<img[^>]*>", "", body)          # screenshots
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return f"{data['title']}\n\n{body}".strip()


def make(row):
    cfg = repo_cfg(row["repo"])
    path = REPOS_DIR / row["repo"]
    tid = f"{row['repo']}-{row['pr'] or row['sha'][:8]}"
    tdir = TASKS_DIR / tid
    (tdir / "context").mkdir(parents=True, exist_ok=True)

    status = git(["diff", "--name-status", row["base"], row["sha"]], cwd=path)
    changed, added, deleted = [], [], []
    for line in status.splitlines():
        st, *paths = line.split("\t")
        f = paths[-1]
        if not layer_of(f):
            continue
        changed.append(f)
        (added if st.startswith("A") else deleted if st.startswith("D") else []).append(f)

    for f in changed:
        if f in added:
            continue
        dest = tdir / "context" / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(git(["show", f"{row['base']}:{f}"], cwd=path), encoding="utf8")

    old = tdir / "task.json"
    old = json.loads(old.read_text(encoding="utf8")) if old.exists() else {}
    if old.get("request_source") in ("github", "manual"):
        request, source = old["request"], old["request_source"]      # never overwrite
    else:
        request = pr_text(cfg["github"], row["pr"]) if row["pr"] else None
        source = "github"
        if not request:
            # fallback: every commit message in the change (for a merge commit, the PR's commits)
            msgs = git(["log", "--no-merges", "--format=%B%n---", f"{row['base']}..{row['sha']}"], cwd=path)
            request = msgs.replace("\n---\n", "\n").strip() or \
                git(["log", "-1", "--format=%B", row["sha"]], cwd=path).strip()
            noise = re.compile(r"^(co-authored-by|signed-off-by|source):|^(fix: lint|lint|suggested fixes|"
                               r"improvement|wip|merge branch|migration)\b", re.I)
            lines = [re.sub(r"\s*\(#?[A-Z]*-?\d+\)", "", l).strip() for l in request.splitlines()]
            request = "\n".join(dict.fromkeys(l for l in lines if l and not noise.match(l)))
            source = "commits"
    (tdir / "reference.diff").write_text(
        git(["diff", row["base"], row["sha"], "--", *changed], cwd=path), encoding="utf8")

    task = {
        "id": tid, "repo": row["repo"], "pr": row["pr"], "base": row["base"], "ref": row["sha"],
        "date": row["date"], "request": request,
        "request_source": source,   # github | commits | manual (set 'manual' after editing by hand)
        "files": changed, "new_files": added, "deleted_files": deleted,
        "layers": {k: v for k, v in layers_of(changed).items()},
    }
    (tdir / "task.json").write_text(json.dumps(task, indent=2, ensure_ascii=False), encoding="utf8")
    print(f"  {tid}: {len(changed)} files, layers {'+'.join(task['layers'])}")


def main():
    with (RESULTS_DIR / "candidates.csv").open(encoding="utf8") as f:
        rows = [r for r in csv.DictReader(f) if r["selected"].strip().lower() in ("y", "yes", "1", "x")]
    if not rows:
        print("No rows marked 'y' in results/candidates.csv; select some first.")
        return
    print(f"Building {len(rows)} tasks")
    for r in rows:
        make(r)
    print("\nNext: read each tasks/*/task.json 'request'. If it does not describe the feature "
          "clearly, edit it by hand (keep it to what a product manager would write) and set "
          "\"request_source\": \"manual\" so it is never overwritten. Re-running this script "
          "later (e.g. with GITHUB_TOKEN set) only refreshes requests that came from commits. "
          "Then run: python -m pilot.run_llm <provider:model> ...")


if __name__ == "__main__":
    main()
