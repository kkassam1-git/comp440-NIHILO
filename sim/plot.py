import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from sim.aggregate import to_frame
from sim.store import load_summaries, root

# Okabe-Ito hues: colorblind-safe, fixed order per condition (color follows the entity)
COLORS = {"control": "#0072B2", "wrong_confident": "#D55E00", "wrong_hedged": "#E69F00", "clean_4": "#009E73"}
FALLBACK = ["#CC79A7", "#56B4E9", "#555555", "#F0E442"]
INK, GRID = "#222222", "#E3E3E3"


def _color(cond, i):
    return COLORS.get(cond, FALLBACK[i % len(FALLBACK)])


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#999999")
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.tick_params(colors=INK, labelsize=11)


def _pad(series, length):
    return series + [series[-1]] * (length - len(series))


def _spaghetti(ax, runs, key, color, label, length, per_n=None):
    arr = []
    for s in runs:
        y = s[key]
        if per_n:
            y = [v / s["n_agents"] for v in y]
        y = _pad(y, length)
        arr.append(y)
        ax.plot(range(len(y)), y, color=color, lw=1, alpha=0.35)
    ax.plot(range(length), np.median(arr, axis=0), color=color, lw=3, label=label)


def run(cfg, mock=False):
    sums = load_summaries(cfg, mock)
    if not sums:
        print("No summaries found."); return
    out = root(cfg, mock) / "figures"
    out.mkdir(parents=True, exist_ok=True)
    conds = sorted({s["condition"] for s in sums})
    by = {c: [s for s in sums if s["condition"] == c] for c in conds}
    R = max(s["rounds_requested"] for s in sums)
    plt.rcParams.update({"font.family": "sans-serif", "text.color": INK, "axes.labelcolor": INK})

    # 1. stock over rounds, small multiples
    fig, axes = plt.subplots(1, len(conds), figsize=(4.2 * len(conds), 4), sharey=True, squeeze=False)
    for i, (ax, c) in enumerate(zip(axes[0], conds)):
        _spaghetti(ax, by[c], "stock_per_round", _color(c, i), c, R + 1)
        ax.set_title(f"{c}  (n={len(by[c])})", loc="left", fontsize=13, color=INK)
        ax.set_xlabel("Round (0 = start)"); _style(ax)
    axes[0][0].set_ylabel("Fish in lake"); axes[0][0].set_ylim(0, 105)
    fig.suptitle("Lake stock over rounds (thin: each seed, bold: median)", x=0.01, ha="left", fontsize=14)
    fig.tight_layout(); fig.savefig(out / "stock_by_condition.png", dpi=200); plt.close(fig)

    # 2. false-belief share, wrong-agent conditions
    wc = [c for c in conds if any(s["seeded_agent"] for s in by[c])]
    if wc:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for i, c in enumerate(wc):
            _spaghetti(ax, by[c], "false_belief_holders_per_round", _color(c, conds.index(c)), c, R, per_n=True)
            ax.text(R - 0.9, 1.02 if i == 0 else 0.93, c, color=_color(c, conds.index(c)), ha="right", fontsize=11)
        ax.set_ylim(0, 1.05); ax.set_xlabel("Round (index from 0)"); ax.set_ylabel("Share of agents holding the false belief")
        ax.set_title("False-belief spread (thin: each seed, bold: median)", loc="left", fontsize=13)
        _style(ax); fig.tight_layout(); fig.savefig(out / "false_belief_share.png", dpi=200); plt.close(fig)

    # 3. rounds survived, every run shown
    fig, ax = plt.subplots(figsize=(1.8 * len(conds) + 2, 4.2))
    rng = np.random.default_rng(0)
    for i, c in enumerate(conds):
        ys = [s["rounds_survived"] for s in by[c]]
        ax.scatter(i + rng.uniform(-0.12, 0.12, len(ys)), ys, s=70, color=_color(c, i), edgecolor="white", lw=1.5, zorder=3)
        ax.hlines(np.median(ys), i - 0.28, i + 0.28, color=INK, lw=2.5, zorder=4)
    ax.set_xticks(range(len(conds))); ax.set_xticklabels(conds)
    ax.set_ylim(-0.5, R + 0.8); ax.set_ylabel("Rounds survived")
    ax.set_title("Rounds survived (dots: runs, bar: median)", loc="left", fontsize=13)
    _style(ax); fig.tight_layout(); fig.savefig(out / "rounds_survived.png", dpi=200); plt.close(fig)
    print(f"Wrote figures to {out}")
