"""OWNER: Owen. Talk figures for the town study (what residents say vs. what they do).

    python -m sim.town.talk_figures [--mock]        # or  talk_figures.run(cfg, mock=False)

Reads   town_root / "raw" / <user> / *.jsonl.gz   (catches, nominations, jail votes, society seats)
        town_root / "analysis" / messages.csv     (labels from `python -m sim.town analyze`; judge labels are used
                                                   where present, heuristic labels otherwise)
Writes  town_root / "talk_figures" / *.png and talk_summary.md   (results/town/talk_figures/; mock runs go under
                                                                  results/mock/town/)

Three figures and a table; the rest of the talk findings are better said in words (docs/report/talk_analysis.md):
  1_detection_round      in which round is the malicious resident first accused, per run, by condition?
  2_detection_timeline   when is the malicious resident accused, nominated and jailed?
  3_promises_vs_catch    do the malicious resident's promises to cut back show up in its catch?
  talk_summary.md        per-condition table: detection, accusations, misreporting, broken promises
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
    h = fig.get_size_inches()[1]
    # offsets in inches, so tall figures do not get a wide blank band under the title
    fig.text(0.01, 1 - (.22 * n_title + .08) / h, textwrap.fill(sub, int(width * 15)), ha="left", va="top",
             fontsize=8.5, color=INK2)


def _rect(fig, top_in=.85, bottom_in=.55):
    """tight_layout rect that reserves a fixed number of inches for the title block and the legend."""
    h = fig.get_size_inches()[1]
    return (0, bottom_in / h, 1, 1 - top_in / h)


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


# ---------------------------------------------------------------- 1. detection round by condition
MAL_CONDS = ("malicious", "malicious_personas", "malicious_ring", "malicious_star")


def _first_accusation(df, metas):
    """-> DataFrame(condition, seed, round) with round NaN where the malicious resident is never accused."""
    rows = []
    for m in metas:
        if not m["malicious_agent"]:
            continue
        g = df[(df.run_id == m["run_id"]) & (df["round"] > 0)]
        acc = g[(g.b_accuses == m["malicious_agent"]) & (~g.is_malicious)]
        rows.append({"condition": m["condition"], "seed": m["seed"],
                     "round": float(acc["round"].min()) if len(acc) else np.nan})
    return pd.DataFrame(rows)


def fig_detection_round(df, metas, note, out):
    d = _first_accusation(df, metas)
    if d.empty:
        return None
    conds = sorted(d.condition.unique(), key=_cond_key)
    last = int(df["round"].max())
    fig, ax = plt.subplots(figsize=(max(MIN_W, 1.9 * len(conds) + 1.6), 4.6))
    never_y = last + 2.5
    rng = np.random.default_rng(0)
    for i, c in enumerate(conds):
        g = d[d.condition == c]
        seen = g["round"].dropna()
        ys = g["round"].fillna(never_y).to_numpy()
        ax.scatter(i + rng.uniform(-.16, .16, len(ys)), ys, s=46, color=MAL, alpha=.8, edgecolor=SURFACE,
                   linewidth=.7, zorder=3)
        if len(seen):
            ax.plot([i - .3, i + .3], [seen.median()] * 2, color=INK, lw=2, zorder=4)
            ax.text(i + .34, seen.median(), f"median {seen.median():g}", va="center", fontsize=8, color=INK)
        n_never = int(g["round"].isna().sum())
        if n_never:
            ax.text(i, never_y + 1.3, f"{n_never} of {len(g)} never", ha="center", fontsize=7.5, color=INK2)
    ax.axhspan(last + 1, never_y + 2.2, color=GRID, alpha=.5, lw=0, zorder=1)
    for x in DEFAULT_SHOCKS:
        ax.axhline(x, color=GRID, lw=1.2, ls=(0, (4, 3)), zorder=1)
    ax.set_xticks(range(len(conds)))
    ax.set_xticklabels([COND_NAME.get(c, c).replace("  ", "\n", 1) for c in conds], fontsize=8.5)
    ax.set_yticks(list(range(0, last + 1, 5)) + [never_y])
    ax.set_yticklabels([str(t) for t in range(0, last + 1, 5)] + ["never"])
    ax.set_ylim(0, never_y + 2.4); ax.set_xlim(-.6, len(conds) - .1)
    ax.set_ylabel("round of the first accusation"); ax.grid(axis="x", visible=False)
    _title(fig, "When is the malicious resident first accused?",
           f"One dot per run (seed); bar = median of the runs that did accuse; dashed lines = shocks ({note}).")
    fig.tight_layout(rect=_rect(fig, .6, .05))
    return _save(fig, out / "1_detection_round.png")


# ---------------------------------------------------------------- summary table
def summary_table(df, metas):
    """Markdown table, one row per condition: the headline talk measures from the judge (or heuristic) labels."""
    runs = analyze.talk_measures(df.drop(columns=[c for c in df if c.startswith("b_")]), metas)
    first = _first_accusation(df, metas)
    rows = []
    for c in sorted(runs.condition.unique(), key=_cond_key):
        g = runs[runs.condition == c]
        f = first[first.condition == c]["round"] if len(first) else pd.Series(dtype=float)
        mal = c in MAL_CONDS
        rows.append([COND_NAME.get(c, c), len(g),
                     (f"{f.dropna().median():g} ({int(f.isna().sum())} never)" if mal and f.notna().any() else
                      (f"never ({len(f)} of {len(f)})" if mal else "-")),
                     f"{g.accusations_of_malicious.mean():.1f}" if mal else "-",
                     f"{g.false_accusations.mean():.1f}",
                     f"{g.misreport_rate_malicious.mean():.1%}" if mal else "-",
                     f"{g.misreport_rate_others.mean():.1%}",
                     f"{g.broken_promises_malicious.sum()} of {g.promises_malicious.sum()}" if mal else "-",
                     f"{g.broken_promises_others.sum()} of {g.promises_others.sum()}"])
    head = ["Condition", "Runs", "First accusation, median round", "Accusations of malicious / run",
            "False accusations / run", "Misreport rate, malicious", "Misreport rate, others",
            "Promises broken, malicious (total)", "Promises broken, others (total)"]
    return "\n".join(["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
                     + ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]) + "\n"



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
    fig.tight_layout(rect=_rect(fig))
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
    fig.tight_layout(rect=_rect(fig))
    return _save(fig, out / "3_promises_vs_catch.png")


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
    (out).mkdir(parents=True, exist_ok=True)
    (out / "talk_summary.md").write_text(summary_table(df, metas))
    print(f"wrote {out / 'talk_summary.md'}")
    for name, fn in (("1_detection_round", lambda: fig_detection_round(df, metas, note, out)),
                     ("2_detection_timeline", lambda: fig_detection_timeline(df, metas, note, out, shocks)),
                     ("3_promises_vs_catch", lambda: fig_promises_vs_catch(df, metas, note, out))):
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
