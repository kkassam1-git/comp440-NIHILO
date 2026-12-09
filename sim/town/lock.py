"""Is the simulation the same as at the lock tag? Checked before every official run and again by `aggregate`.

Only files that decide what happens in a run are locked: the town config and everything `sim.town.runner` imports.
Results commits, analysis and figure code, docs and this command-line wrapper can change freely after the lock.
"""
import subprocess

from sim.config import ROOT

LOCK_TAG = "v2-lock"

LOCKED_PATHS = [
    "config/town.yaml", "config/personas.yaml", "config/sim.yaml", "config/models.yaml",
    "sim/__init__.py", "sim/beliefs.py", "sim/cache.py", "sim/client.py", "sim/config.py", "sim/network.py",
    "sim/parsing.py", "sim/pricing.py", "sim/prompts.py", "sim/runner.py", "sim/society.py", "sim/store.py",
    "sim/world.py",
    "sim/town/__init__.py", "sim/town/engine.py", "sim/town/measures.py", "sim/town/parsing.py",
    "sim/town/prompts.py", "sim/town/runner.py", "sim/town/society.py",
]


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10)


def changed_since_lock(commit=None):
    """Locked files that differ from LOCK_TAG, in `commit` or (commit=None) in this checkout including uncommitted
    edits. Returns a list of paths ([] = identical), or None if it cannot be checked (no git, tag or commit)."""
    try:
        if _git("rev-parse", "-q", "--verify", f"refs/tags/{LOCK_TAG}").returncode:
            return None
        r = _git("diff", "--name-only", LOCK_TAG, *([commit] if commit else []), "--", *LOCKED_PATHS)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode:
        return None
    return [p for p in r.stdout.splitlines() if p]


def check_runs(commits):
    """commits: run_id -> recorded git commit. Returns (matching run ids, {run_id: reason} for the rest)."""
    verdict, ok, bad = {}, [], {}
    for run_id, c in commits.items():
        if c not in verdict:
            verdict[c] = changed_since_lock(c) if c else None
        v = verdict[c]
        if v == []:
            ok.append(run_id)
        else:
            bad[run_id] = ("commit not recorded or not in this clone (git fetch?)" if v is None
                           else "differs from " + LOCK_TAG + " in " + ", ".join(v))
    return ok, bad
