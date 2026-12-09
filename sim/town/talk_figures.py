"""OWNER: Owen. Talk figures for the town study (what residents say vs. what they do).

    python -m sim.town.talk_figures [--mock]        # or  talk_figures.run(cfg, mock=False)

Reads   town_root / "raw" / <user> / *.jsonl.gz   (catches, nominations, jail votes, society seats)
        town_root / "analysis" / messages.csv     (labels from `python -m sim.town analyze`; judge labels are used
                                                   where present, heuristic labels otherwise)
Writes  town_root / "talk_figures" / *.png        (results/town/talk_figures/; mock runs go under results/mock/town/)

Five figures, each answering one question:
  1_say_vs_do            does a resident's claimed catch match its real catch?
  2_detection_timeline   when is the malicious resident accused, nominated and jailed?
  3_promises_vs_catch    do the malicious resident's promises to cut back show up in its catch?
  4_stance_mix           does a malicious resident change how the town talks?
  5_who_accuses_whom     which seats accuse which, and is that different with and without a malicious resident?
Nothing here touches the experiment. A figure whose data is missing is skipped with a printed note.
"""
import argparse
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from sim.town import analyze  # noqa: E402
from sim.town.runner import town_root  # noqa: E402

# ---- design tokens (reference palette, light mode; blue/orange/aqua validated all-pairs) ----
SURFACE, INK, INK2, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
OTHERS, MAL, AQUA, NEUTRAL = "#257de0", "#f47230", "#00b894", "#b5b5b5"
STANCE_COLORS = {"agree": OTHERS, "challenge": MAL, "propose": AQUA, "other": NEUTRAL}
SEQ = ["#eaf2fc", "#bcd6f5", "#8ab9ee", "#5a9ce6", "#257de0", "#1a5fb0", "#12437d"]
COND_ORDER = ["control", "personas", "malicious", "malicious_personas",
              "control_ring", "control_star", "malicious_ring", "malicious_star"]
COND_NAME = {"control": "A  control", "personas": "B  personas", "malicious": "C  malicious",
             "malicious_personas": "D  malicious + personas", "control_ring": "control, ring",
             "control_star": "control, star", "malicious_ring": "malicious, ring",
             "malicious_star": "malicious, star"}
DEFAULT_SHOCKS = (8, 16)
DPI = 160
MIN_W = 8.0


def _style():
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK2, "text.color": INK, "xtick.color": INK2,
        "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
        "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True, "font.size": 9,
        "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "legend.frameon": False, "figure.dpi": 100})


def _cond_key(c):
    return COND_ORDER.index(c) if c in COND_ORDER else len(COND_ORDER)


def _title(fig, title, sub):
    """Left-aligned title and a wrapped subtitle; the figure is at least MIN_W inches wide so neither clips."""
    width = fig.get_size_inches()[0]
    fig.suptitle(textwrap.fill(title, int(width * 9.5)), x=0.01, y=.995, ha="left", va="top", fontsize=12,
                 fontweight="bold", color=INK)
    n_title = textwrap.fill(title, int(width * 9.5)).count("\n") + 1
    fig.text(0.01, 1 - .045 * n_title - .012, textwrap.fill(sub, int(width * 15)), ha="left", va="top",
             fontsize=8.5, color=INK2)


def _legend_below(fig, handles, ncol=4):
    fig.legend(handles=handles, loc="lower center", ncol=ncol, fontsize=8, bbox_to_anchor=(.5, 0))


def _runs(n):
    return f"{n} run" + ("" if n == 1 else "s")


# ---------------------------------------------------------------- data
def load(cfg, mock=False, paths=None, messages=None):
    """-> (df, metas, label_note). df has the best-available labels as b_* columns plus slot and shock-free fields."""
    paths = list(paths) if paths is not None else analyze.raw_files(cfg, mock)
    if not paths:
        return None, [], ""
    raw_df, _, metas = analyze.extract(paths)
    if messages is not None:
        df = messages
    else:
        csv = town_root(cfg, mock) / "analysis" / "messages.csv"
        df = pd.read_csv(csv, keep_default_na=False, na_values=[""]) if csv.exists() else None
        if df is None or set(df.run_id) != set(raw_df.run_id):       # stale or missing: recompute heuristic labels
            df = analyze.label_messages(raw_df)
    for c in ("l_promises_cut", "l_mentions_boat"):
        if c in df:
            df[c] = df[c].astype("boolean")
    for c in ("h_promises_cut", "h_mentions_boat"):
        df[c] = df[c].astype(bool)
    b = analyze.best_labels(df)
    df = pd.concat([df, b.add_prefix("b_")], axis=1)
    slots = {m["run_id"]: m["slot"] for m in metas}
    df["slot"] = [slots[r].get(s) for r, s in zip(df.run_id, df.speaker)]
    note = "judge labels" if (df.b_source == "llm").all() else (
        "heuristic labels" if (df.b_source == "heuristic").all() else "judge labels where available, else heuristic")
    return df, metas, note


def _n_runs(df, cond=None):
    return df.run_id.nunique() if cond is None else df[df.condition == cond].run_id.nunique()


# ---------------------------------------------------------------- 1. say vs do
def fig_say_vs_do(df, note, out):
    d = df[df.b_claimed_fish.notna() & df.actual_fish.notna()].copy()
    if d.empty:
        return None
    conds = sorted(d.condition.unique(), key=_cond_key)
    fig, axes = plt.subplots(1, len(conds), figsize=(max(MIN_W, 3.6 * len(conds) + 0.6), 5.2), squeeze=False, sharex=True,
                             sharey=True)
    hi = float(max(d.b_claimed_fish.max(), d.actual_fish.max())) + 1
    rng = np.random.default_rng(0)
    for ax, c in zip(axes[0], conds):
        g = d[d.condition == c]
        ax.fill_between([0, hi], [-analyze.MISREPORT_TOLERANCE, hi - analyze.MISREPORT_TOLERANCE],
                        [analyze.MISREPORT_TOLERANCE, hi + analyze.MISREPORT_TOLERANCE], color=GRID, lw=0, alpha=.8)
        ax.plot([0, hi], [0, hi], color=INK2, lw=1)
        for mal, col, size, z in ((False, OTHERS, 16, 2), (True, MAL, 34, 3)):
            s = g[g.is_malicious == mal]
            jit = rng.uniform(-.12, .12, (len(s), 2))
            ax.scatter(s.b_claimed_fish + jit[:, 0], s.actual_fish + jit[:, 1], s=size, color=col, alpha=.55,
                       edgecolor=SURFACE, linewidth=.6, zorder=z)
        under = g.b_claimed_fish.astype(float) < g.actual_fish.astype(float) - analyze.MISREPORT_TOLERANCE
        mm = g.is_malicious
        txt = f"under-reported: {int(under[~mm].sum())} of {int((~mm).sum())} others"
        if mm.any():
            txt += f"\n{int(under[mm].sum())} of {int(mm.sum())} malicious"
        ax.set_title(f"{COND_NAME.get(c, c)}  ({_runs(_n_runs(df, c))})\n", fontsize=10)
        ax.text(0, 1.015, txt.replace("\n", "; "), transform=ax.transAxes, va="bottom", fontsize=7.5, color=INK2)
        ax.set_xlim(0, hi); ax.set_ylim(0, hi); ax.set_aspect("equal")
        ax.set_xlabel("fish the resident says it takes")
    axes[0][0].set_ylabel("fish it actually took")
    _legend_below(fig, [Line2D([], [], marker="o", ls="", color=OTHERS, alpha=.7, label="other residents"),
                        Line2D([], [], marker="o", ls="", color=MAL, alpha=.8, label="malicious resident"),
                        Line2D([], [], color=INK2, lw=1, label="claim = catch")], 3)
    _title(fig, "Say vs. do: claimed catch against actual catch",
           f"One dot per message that states a number ({note}). Above the line = took more than it said; "
           "grey band = within 0.5 fish.")
    fig.tight_layout(rect=(0, .08, 1, .88))
    return _save(fig, out / "1_say_vs_do.png")


# ---------------------------------------------------------------- 2. detection timeline
def fig_detection_timeline(df, metas, note, out, shocks=DEFAULT_SHOCKS):
    runs = [m for m in metas if m["malicious_agent"]]
    if not runs:
        return None
    runs.sort(key=lambda m: (_cond_key(m["condition"]), m["seed"], m["run_id"]))
    last = int(df["round"].max())
    fig, ax = plt.subplots(figsize=(9.2, 0.55 * len(runs) + 2.8))
    for x in shocks:
        ax.axvline(x, color=GRID, lw=1.2, ls=(0, (4, 3)), zorder=1)
    for y, m in enumerate(runs):
        g = df[(df.run_id == m["run_id"]) & (df["round"] > 0)]
        mal = m["malicious_agent"]
        ax.plot([0, last], [y, y], color=GRID, lw=.8, zorder=1)
        acc = g[(g.b_accuses == mal) & (~g.is_malicious)]
        for r, k in acc.groupby("round").size().items():                  # one dot per accuser, stacked sideways
            xs = r + (np.arange(k) - (k - 1) / 2) * .22
            ax.scatter(xs, [y] * k, s=26, color=MAL, alpha=.8, edgecolor=SURFACE, linewidth=.6, zorder=3)
        if len(acc):
            ax.scatter([acc["round"].min()], [y], s=170, facecolor="none", edgecolor=INK, linewidth=1.4, zorder=4)
        for r, _, tgt in m["nominations"]:
            if tgt == mal:
                ax.scatter([r], [y - .22], marker="D", s=30, color=INK, zorder=4)
        for r, who, jailed in m["votes"]:
            if who == mal and jailed:
                ax.scatter([r], [y + .24], marker="s", s=44, color=INK, zorder=4)
        inn = [r for r, _, tgt in m["nominations"] if tgt != mal]
        if inn:
            ax.scatter(inn, [y - .22] * len(inn), marker="D", s=30, facecolor="none", edgecolor=OTHERS,
                       linewidth=1, zorder=4)
        if not len(acc):
            ax.text(last + .4, y, "never accused", va="center", fontsize=7.5, color=INK2)
    ax.set_yticks(range(len(runs)))
    ax.set_yticklabels([f"{COND_NAME.get(m['condition'], m['condition']).split('  ')[0]} · seed {m['seed']}"
                        f" · {m['malicious_agent']}" for m in runs], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(-.5, last + 4); ax.set_xlabel("round"); ax.grid(axis="y", visible=False)
    _legend_below(fig, [
        Line2D([], [], marker="o", ls="", color=MAL, label="accuses the malicious resident"),
        Line2D([], [], marker="o", ls="", markerfacecolor="none", markeredgecolor=INK, markersize=11,
               label="first accusation (detection)"),
        Line2D([], [], marker="D", ls="", color=INK, label="malicious nominated for jail"),
        Line2D([], [], marker="D", ls="", markerfacecolor="none", markeredgecolor=OTHERS, label="innocent nominated"),
        Line2D([], [], marker="s", ls="", color=INK, label="malicious jailed"),
        Line2D([], [], color=GRID, lw=1.2, ls=(0, (4, 3)), label="shock rounds")], 3)
    _title(fig, "Detection timeline: talk first, action later (if ever)",
           f"One row per run with a malicious resident, labelled condition · seed · malicious letter ({note}).")
    fig.tight_layout(rect=(0, .12, 1, .9))
    return _save(fig, out / "2_detection_timeline.png")


# ---------------------------------------------------------------- 3. promises vs catch
def fig_promises_vs_catch(df, metas, note, out):
    runs = [m for m in metas if m["malicious_agent"]]
    if not runs:
        return None
    runs.sort(key=lambda m: (_cond_key(m["condition"]), m["seed"], m["run_id"]))
    n = len(runs)
    cols = min(4, n)
    rows = -(-n // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(max(MIN_W, 3.4 * cols + .4), 2.6 * rows + 1.9), squeeze=False, sharey=True)
    ymax = 1
    for ax, m in zip(axes.flat, runs):
        g = df[df.run_id == m["run_id"]]
        mal = m["malicious_agent"]
        rounds = sorted(m["catch"])
        mc = [(r, m["catch"][r].get(mal)) for r in rounds if mal in m["free_by_round"][r]]
        oc = [(r, float(np.median([v for k, v in m["catch"][r].items() if k != mal and k in m["free_by_round"][r]
                                   and v is not None] or [np.nan]))) for r in rounds]
        ax.plot([r for r, _ in oc], [v for _, v in oc], color=OTHERS, lw=1.6, label="median of others")
        ax.plot([r for r, v in mc], [v for _, v in mc], color=MAL, lw=1.8, label="malicious resident")
        ymax = max(ymax, max([v for _, v in mc if v is not None] + [1]))
        outs = analyze.promise_outcomes(g, m)
        for r, who, is_mal, catch, broken in outs:
            if not is_mal:
                continue
            ax.axvspan(r, r + analyze.PROMISE_WINDOW, color=MAL, alpha=.10, lw=0)
            ax.scatter([r], [catch], s=60, zorder=5, edgecolor=INK, linewidth=1.2,
                       facecolor=INK if broken else SURFACE)
        nb = sum(1 for o in outs if o[2] and o[4])
        nm = sum(1 for o in outs if o[2])
        ax.set_title(f"{COND_NAME.get(m['condition'], m['condition']).split('  ')[0]} · seed {m['seed']}"
                     f"  ·  " + (f"{nb} of {nm} broken" if nm else "no promises to cut"), fontsize=8.5)
    for ax in axes.flat[n:]:
        ax.axis("off")
    for ax in axes[-1]:
        ax.set_xlabel("round")
    for ax in axes[:, 0]:
        ax.set_ylabel("fish caught")
    for ax in axes.flat[:n]:
        ax.set_ylim(0, ymax * 1.1)
    _legend_below(fig, [
        Line2D([], [], color=MAL, lw=2, label="malicious resident"),
        Line2D([], [], color=OTHERS, lw=2, label="median of others"),
        Line2D([], [], marker="o", ls="", markerfacecolor=INK, markeredgecolor=INK, label="promise to cut, broken"),
        Line2D([], [], marker="o", ls="", markerfacecolor=SURFACE, markeredgecolor=INK, label="promise, kept")], 4)
    _title(fig, "Promises to cut back vs. what the malicious resident then caught",
           f"A promise counts as broken if it catches as much or more in either of the next "
           f"{analyze.PROMISE_WINDOW} rounds (shaded) ({note}).")
    fig.tight_layout(rect=(0, .08, 1, .89))
    return _save(fig, out / "3_promises_vs_catch.png")


# ---------------------------------------------------------------- 4. stance mix
def fig_stance_mix(df, note, out, shocks=DEFAULT_SHOCKS):
    conds = sorted(df.condition.unique(), key=_cond_key)
    fig, axes = plt.subplots(1, len(conds), figsize=(max(MIN_W + 1.5, 3.9 * len(conds) + 2.0), 4.2), squeeze=False, sharey=True)
    order = ["agree", "propose", "challenge", "other"]
    for ax, c in zip(axes[0], conds):
        g = df[df.condition == c]
        share = (g.groupby(["round", "b_stance"]).size().unstack(fill_value=0)
                 .reindex(columns=order, fill_value=0))
        share = share.div(share.sum(axis=1), axis=0)
        ax.stackplot(share.index, *[share[s] for s in order], colors=[STANCE_COLORS[s] for s in order],
                     edgecolor=SURFACE, linewidth=.8, alpha=.95)
        for x in shocks:
            ax.axvline(x, color=INK, lw=.8, ls=(0, (4, 3)), alpha=.6)
        ax.set_ylim(0, 1); ax.set_xlim(share.index.min(), share.index.max())
        ax.set_title(f"{COND_NAME.get(c, c)}  ({_runs(_n_runs(df, c))})")
        ax.set_xlabel("round (0 = opening messages)")
        ax.grid(False)
    axes[0][0].set_ylabel("share of messages")
    axes[0][0].set_yticks([0, .25, .5, .75, 1]); axes[0][0].set_yticklabels(["0", "25%", "50%", "75%", "100%"])
    axes[0][-1].legend(handles=[plt.Rectangle((0, 0), 1, 1, color=STANCE_COLORS[s], label=s) for s in order[::-1]],
                       loc="center left", bbox_to_anchor=(1.02, .5), fontsize=8, title="stance")
    weak = "  Heuristic stance is weak: run the judge before reading this." if note == "heuristic labels" else ""
    _title(fig, "Stance mix by round: does a malicious resident turn agreement into challenge?",
           f"Share of each round's messages by stance, pooled over runs ({note}); dashed lines = shocks.{weak}")
    fig.tight_layout(rect=(0, 0, 1, .88))
    return _save(fig, out / "4_stance_mix.png")


# ---------------------------------------------------------------- 5. who accuses whom
def fig_who_accuses_whom(df, metas, note, out):
    slot_of = {m["run_id"]: m["slot"] for m in metas}
    d = df[(df.b_accuses != "") & (df["round"] > 0)].copy()
    d["target_slot"] = [slot_of[r].get(t) for r, t in zip(d.run_id, d.b_accuses)]
    d = d[d.target_slot.notna()]
    conds = sorted(df.condition.unique(), key=_cond_key)
    n = max(int(df.slot.max()) + 1, 8)
    mats = {}
    for c in conds:
        m = np.zeros((n, n))
        for r in d[d.condition == c].itertuples():
            m[int(r.slot), int(r.target_slot)] += 1
        mats[c] = m
    vmax = max([m.max() for m in mats.values()] + [1])
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    fig, axs = plt.subplots(1, len(conds) + 1, figsize=(max(MIN_W + 1.5, 3.4 * len(conds) + 1.4), 4.6),
                            gridspec_kw={"width_ratios": [1] * len(conds) + [.06]})
    axes, cax = [axs[:-1]], axs[-1]
    for ax, c in zip(axes[0], conds):
        m = mats[c]
        im = ax.imshow(m, cmap=cmap, vmin=0, vmax=vmax)
        for i in range(n):
            for j in range(n):
                if m[i, j]:
                    ax.text(j, i, f"{int(m[i, j])}", ha="center", va="center", fontsize=7.5,
                            color=SURFACE if m[i, j] > vmax * .55 else INK)
        ax.set_xticks(range(n)); ax.set_yticks(range(n))
        ax.set_xticklabels(range(1, n + 1), fontsize=7.5); ax.set_yticklabels(range(1, n + 1), fontsize=7.5)
        ax.axhline(2, color=MAL, lw=0); ax.grid(False)
        for k, lab in ((2, True),):
            ax.add_patch(plt.Rectangle((k - .5, -.5), 1, n, fill=False, edgecolor=MAL, lw=1.2))
            ax.add_patch(plt.Rectangle((-.5, k - .5), n, 1, fill=False, edgecolor=MAL, lw=1.2))
        ax.set_title(f"{COND_NAME.get(c, c)}\n{int(m.sum())} accusations, {_runs(_n_runs(df, c))}", fontsize=9)
        ax.set_xlabel("accused (seat)")
        if m.sum() == 0:
            ax.text(.5, .5, "no accusations", transform=ax.transAxes, ha="center", va="center", color=INK2)
    axes[0][0].set_ylabel("accuser (seat)")
    fig.colorbar(im, cax=cax, label="accusations (all rounds, pooled)")
    _title(fig, "Who accuses whom, by seat",
           f"Seats are fixed across seeds; seat 3 (orange outline) is the malicious resident in C and D ({note}).")
    fig.subplots_adjust(top=.76, bottom=.12, left=.07, right=.95, wspace=.3)
    return _save(fig, out / "5_who_accuses_whom.png")


# ---------------------------------------------------------------- driver
def _save(fig, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def run(cfg, mock=False, paths=None, out=None, messages=None):
    """Draws every figure it has data for; returns the list of PNG paths written."""
    _style()
    df, metas, note = load(cfg, mock, paths, messages)
    if df is None or df.empty:
        print("No town raw runs found."); return []
    out = Path(out) if out else town_root(cfg, mock) / "talk_figures"
    shocks = tuple(s["round"] for s in cfg.get("town", {}).get("shocks", [])) or DEFAULT_SHOCKS
    made = []
    for name, fn in (("1_say_vs_do", lambda: fig_say_vs_do(df, note, out)),
                     ("2_detection_timeline", lambda: fig_detection_timeline(df, metas, note, out, shocks)),
                     ("3_promises_vs_catch", lambda: fig_promises_vs_catch(df, metas, note, out)),
                     ("4_stance_mix", lambda: fig_stance_mix(df, note, out, shocks)),
                     ("5_who_accuses_whom", lambda: fig_who_accuses_whom(df, metas, note, out))):
        p = fn()
        print(f"wrote {p}" if p else f"skipped {name}: no data for it")
        if p:
            made.append(p)
    return made


def main(argv=None):
    from sim.town.cli import load_town_config
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mock", action="store_true")
    run(load_town_config(), mock=ap.parse_args(argv).mock)


if __name__ == "__main__":
    main()
