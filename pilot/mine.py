"""Find merged changes that touch several layers (schema, API, UI) in one commit.

Uses plain git (no GitHub API, no rate limits). Squash-merged PRs appear as one
commit on the default branch; merge commits are diffed against their first parent.

    python -m pilot.mine                 # all repos in repos.json
    python -m pilot.mine umami rallly    # selected repos
"""
import csv
import re
import sys

from .common import REPOS_DIR, RESULTS_DIR, git, layers_of, load_config

MAX_FILES = 12        # relevant (layered) files per change, keeps tasks pilot-sized
MAX_LINES = 600       # added + deleted lines in relevant files
PR_RX = re.compile(r"\(#(\d+)\)|Merge pull request #(\d+)")


def clone(repo):
    path = REPOS_DIR / repo["name"]
    if path.exists():
        print(f"[{repo['name']}] fetching updates")
        git(["fetch", "--quiet", "origin"], cwd=path)
    else:
        print(f"[{repo['name']}] cloning (blobless) ...")
        git(["clone", "--quiet", "--filter=blob:none", "--no-checkout", repo["url"], str(path)], cwd=REPOS_DIR)
    head = git(["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=path).strip()
    return path, head


def commits(path, branch, since):
    log = git(["log", branch, "--first-parent", "--diff-merges=first-parent", f"--since={since}",
               "--name-only", "--date=short", "--format=@@@%H|%P|%ad|%s"], cwd=path)
    for block in log.split("@@@")[1:]:
        head, *files = block.strip().splitlines()
        sha, parents, date, subject = head.split("|", 3)
        yield sha, parents.split()[0] if parents else None, date, subject, [f for f in files if f.strip()]


def changed_lines(path, sha, files):
    out = git(["diff", "--numstat", f"{sha}^1", sha, "--", *files], cwd=path)
    total = 0
    for line in out.splitlines():
        a, d, _ = line.split("\t", 2)
        total += (int(a) if a.isdigit() else 0) + (int(d) if d.isdigit() else 0)
    return total


def mine(repo):
    path, branch = clone(repo)
    rows = []
    for sha, parent, date, subject, files in commits(path, branch, repo.get("since", "2023-01-01")):
        if not parent:
            continue
        layers = layers_of(files)
        if "schema" not in layers or len(layers) < 2:
            continue
        relevant = [f for fs in layers.values() for f in fs]
        if len(relevant) > MAX_FILES:
            continue
        lines = changed_lines(path, sha, relevant)
        if lines > MAX_LINES:
            continue
        m = PR_RX.search(subject)
        rows.append({
            "repo": repo["name"], "sha": sha, "base": parent, "date": date,
            "pr": (m.group(1) or m.group(2)) if m else "",
            "layers": "+".join(k for k in ("schema", "shared", "api", "ui") if k in layers),
            "n_layers": len(layers), "files": len(relevant), "lines": lines,
            "subject": subject,
        })
    # three-or-more-layer changes first, then smaller ones
    rows.sort(key=lambda r: (-r["n_layers"], r["lines"]))
    print(f"[{repo['name']}] {len(rows)} candidate changes "
          f"({sum(r['n_layers'] >= 3 for r in rows)} touch 3+ layers)")
    return rows


def main(names):
    repos = [r for r in load_config()["repos"] if not names or r["name"] in names]
    all_rows = []
    for repo in repos:
        try:
            all_rows += mine(repo)
        except RuntimeError as e:
            print(f"[{repo['name']}] skipped: {e}")
    out = RESULTS_DIR / "candidates.csv"
    with out.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=["repo", "pr", "sha", "base", "date", "layers", "n_layers",
                                          "files", "lines", "subject", "selected"])
        w.writeheader()
        for r in all_rows:
            w.writerow({**r, "selected": ""})
    print(f"\nWrote {len(all_rows)} candidates to {out}")
    print("Next: open it, put 'y' in the 'selected' column for 10-20 good feature changes, "
          "then run: python -m pilot.make_tasks")


if __name__ == "__main__":
    main(sys.argv[1:])
