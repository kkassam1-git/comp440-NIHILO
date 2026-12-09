"""`python -m sim.town status`: where the official runs stand and exactly what each person runs next.

Reads only committed result files and git, so anyone (or their Claude Code) can run it after `git pull`.
"""
import json
import subprocess

from sim.config import ROOT
from sim.town.lock import LOCK_TAG, changed_since_lock
from sim.town.runner import town_root

PHASES = {
    "Phase 2 (main experiment, RQ1 and RQ2)": ["control", "personas", "malicious", "malicious_personas"],
    "Phase 3 (RQ3 stretch, network shape)": ["control_ring", "control_star", "malicious_ring", "malicious_star"],
}
SEEDS = {"Kaif": [1, 2, 3], "Owen": [4, 5, 6], "Laurice": [7, 8]}   # split by seed, as in docs/PLAN.md


def finished_runs(cfg):
    """(condition, seed) -> list of {run_id, user} for official runs that completed (not aborted)."""
    out = {}
    for p in sorted((town_root(cfg, False) / "summaries").glob("*/*.json")):
        s = json.loads(p.read_text())
        if s.get("mock") or s.get("aborted"):
            continue
        out.setdefault((s["condition"], s["seed"]), []).append({"run_id": s["run_id"], "user": s["user"]})
    return out


def aborted_runs(cfg):
    """Runs that stopped early: resume them with --run-id instead of starting over."""
    out = []
    for p in sorted((town_root(cfg, False) / "summaries").glob("*/*.json")):
        s = json.loads(p.read_text())
        if not s.get("mock") and s.get("aborted"):
            out.append(s)
    return out


def missing(done, conditions, seeds):
    return [(c, s) for c in conditions for s in seeds if (c, s) not in done]


def commands_for(todo):
    """One `run` command per condition, listing only the seeds still missing."""
    by_cond = {}
    for c, s in todo:
        by_cond.setdefault(c, []).append(s)
    return [f"python -m sim.town run --condition {c} --seeds {' '.join(map(str, ss))}" for c, ss in by_cond.items()]


def _behind():
    try:
        subprocess.run(["git", "fetch", "-q", "--tags"], cwd=ROOT, capture_output=True, timeout=20)
        r = subprocess.run(["git", "rev-list", "--count", "HEAD..@{u}"], cwd=ROOT, capture_output=True, text=True,
                           timeout=10)
        return int(r.stdout.strip()) if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def report(cfg, fetch=True):
    lines = []
    behind = _behind() if fetch else None
    if behind:
        lines.append(f"!! Your checkout is {behind} commit(s) behind GitHub. Run `git pull --rebase --tags` first, "
                     "then run status again.")
    changed = changed_since_lock()
    lines.append(f"Lock: {'OK, locked files match ' + LOCK_TAG if changed == [] else 'cannot check (git fetch --tags)' if changed is None else 'NOT OK, these differ from ' + LOCK_TAG + ': ' + ', '.join(changed)}")
    done = finished_runs(cfg)
    all_seeds = sorted(s for ss in SEEDS.values() for s in ss)
    started = False
    for title, conds in PHASES.items():
        n_done = sum(1 for c in conds for s in all_seeds if (c, s) in done)
        total = len(conds) * len(all_seeds)
        if title.startswith("Phase 3") and n_done == 0:
            lines.append(f"\n{title}: not started (0/{total}). Optional; the team decides at Sync 2.")
            continue
        lines.append(f"\n{title}: {n_done}/{total} runs done")
        lines.append("  " + "condition".ljust(20) + " ".join(f"s{s}" for s in all_seeds))
        for c in conds:
            cells = [("ok" if (c, s) in done else " .") for s in all_seeds]
            lines.append("  " + c.ljust(20) + " ".join(cells))
        dupes = [(k, v) for k, v in done.items() if k[0] in conds and len(v) > 1]
        for (c, s), v in dupes:
            lines.append(f"  note: {c} seed {s} was run {len(v)} times ({', '.join(x['run_id'] for x in v)}); "
                         "the analysis must keep one. Tell Kaif.")
        if n_done < total and not started:
            started = True
            lines.append("\n  Still to run, by person (copy the commands; each skips seeds already done):")
            for who, seeds in SEEDS.items():
                todo = missing(done, conds, seeds)
                if not todo:
                    lines.append(f"  - {who} (seeds {', '.join(map(str, seeds))}): done")
                    continue
                lines.append(f"  - {who} (seeds {', '.join(map(str, seeds))}): {len(todo)} run(s), about "
                             f"${0.24 * len(todo):.2f}")
                lines += [f"      {cmd}" for cmd in commands_for(todo)]
    ab = aborted_runs(cfg)
    if ab:
        lines.append("\nStopped early (resume with the same id, do not start over):")
        lines += [f"  python -m sim.town run --condition {s['condition']} --seeds {s['seed']} --run-id {s['run_id']}"
                  f"   ({s.get('abort_reason')})" for s in ab]
    return "\n".join(lines)
