"""Shared helpers: paths, config, layer classification, shell calls."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPOS_DIR = ROOT / "repos"          # bare-ish clones used for mining
WORK_DIR = ROOT / "work"            # checkouts used for verification
TASKS_DIR = ROOT / "tasks"
RESULTS_DIR = ROOT / "results"
CONFIG = ROOT / "repos.json"

for d in (REPOS_DIR, WORK_DIR, TASKS_DIR, RESULTS_DIR):
    d.mkdir(exist_ok=True)


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf8"))


def repo_cfg(name):
    for r in load_config()["repos"]:
        if r["name"] == name:
            return r
    sys.exit(f"repo {name!r} not in repos.json")


def run(cmd, cwd=None, check=True, timeout=None):
    """Run a command; return (exit code, combined output)."""
    p = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True,
                       text=True, encoding="utf8", errors="replace", timeout=timeout)
    out = (p.stdout or "") + (p.stderr or "")
    if check and p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {cmd}\n{out[-3000:]}")
    return p.returncode, out


def git(args, cwd, check=True):
    return run(["git", *args], cwd=cwd, check=check)[1]


# ---------------------------------------------------------------- layers
# Order matters: first match wins. Patterns are matched against the
# lower-cased, forward-slash file path.
IGNORE = re.compile(
    r"(^|/)(node_modules|dist|build|\.next|coverage|__tests__|tests?|e2e|cypress|playwright)/"
    r"|\.(test|spec|stories)\.[jt]sx?$|\.(md|mdx|json|lock|ya?ml|png|jpe?g|svg|gif|ico|css|scss|txt)$"
    r"|(^|/)(locales?|i18n|translations|public|docs?)/"
)
LAYERS = [
    ("schema", re.compile(r"\.prisma$|(^|/)(migrations?|drizzle)/|(^|/)(db|database|prisma)/.*schema\.[jt]s$"
                          r"|(^|/)models?/[^/]+\.[jt]s$|(^|/)entities/")),
    ("api", re.compile(r"(^|/)api/|(^|/)(routers?|trpc|server|routes|controllers|handlers|services)/"
                       r"|(^|/)actions?\.[jt]sx?$|(^|/)actions/|route\.[jt]s$|\.(router|service|controller|resolver)\.[jt]s$")),
    ("ui", re.compile(r"\.(tsx|jsx|vue|svelte)$")),
    ("shared", re.compile(r"(^|/)(types?|schemas?|validations?|validators?|lib|utils|hooks|queries)/.*\.[jt]s$"
                          r"|\.(types|schema|d)\.ts$")),
]


def layer_of(path):
    p = path.replace("\\", "/").lower()
    if IGNORE.search(p):
        return None
    for name, rx in LAYERS:
        if rx.search(p):
            return name
    return None


def layers_of(paths):
    out = {}
    for f in paths:
        layer = layer_of(f)
        if layer:
            out.setdefault(layer, []).append(f)
    return out
