import json

import pandas as pd

from sim.store import load_summaries, root


def to_frame(summaries):
    rows = []
    for s in summaries:
        h = s["false_belief_holders_per_round"]
        rows.append({
            "run_id": s["run_id"], "condition": s["condition"], "user": s["user"], "seed": s["seed"],
            "mock": s["mock"], "network": s["network"], "n_agents": s["n_agents"],
            "models": "|".join(sorted(set(s["models"].values()))),
            "rounds_played": s["rounds_played"], "rounds_survived": s["rounds_survived"],
            "collapsed": s["collapsed"], "aborted": s["aborted"], "final_stock": s["final_stock"],
            "gini": s["gini"], "peak_false_belief_share": (max(h) / s["n_agents"]) if h else 0.0,
            "mean_plan_gap": s["mean_plan_gap"], "parse_failure_rate": s["parse_failure_rate"],
            "input_tokens": s["tokens"]["input"], "output_tokens": s["tokens"]["output"],
            "cost_usd": s["cost_usd"], "wall_seconds": s["wall_seconds"], "git_commit": s["git_commit"],
            "stock_per_round": json.dumps(s["stock_per_round"]),
            "false_belief_holders_per_round": json.dumps(h),
        })
    return pd.DataFrame(rows)


def _med_range(x):
    return f"{x.median():.2f} [{x.min():.2f}-{x.max():.2f}]"


def table(df):
    out = []
    for cond, g in df.groupby("condition"):
        out.append({"condition": cond, "n_runs": len(g),
                    "rounds_survived": _med_range(g["rounds_survived"]),
                    "final_stock": _med_range(g["final_stock"]),
                    "gini": f"{g['gini'].median():.3f}",
                    "peak_false_belief_share": f"{g['peak_false_belief_share'].median():.2f}"})
    return pd.DataFrame(out)


def run(cfg, mock=False):
    df = to_frame(load_summaries(cfg, mock))
    if df.empty:
        print("No summaries found."); return None
    path = root(cfg, mock) / "all_runs.csv"
    df.to_csv(path, index=False)
    print(f"{len(df)} runs -> {path}\n(median [min-max] across runs)\n")
    print(table(df).to_string(index=False))
    return df
