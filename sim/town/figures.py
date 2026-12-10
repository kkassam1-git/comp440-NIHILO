"""OWNER: Laurice. Town outcome figures (docs/PLAN.md, Phase 1, Laurice).

    python -m sim.town figures [--mock]           # or  figures.run(cfg, mock=False)

Reads   town_root / "summaries" / <user> / *.json       (one summary per run: outcomes, shocks, per-resident measures)
        town_root / "raw" / <user> / *.jsonl.gz         (only for nominations per round, which summaries don't keep)
        town_root / "analysis" / hand_labels.csv        (optional: hand labels from `python -m sim.town label-sample`)
        town_root / "analysis" / messages.csv           (optional: Owen's judge and heuristic labels, for agreement)
Writes  town_root / "figures" / *.png  (+ kappa.csv when hand labels exist)

  1_lake_per_round          does the lake hold up, and how much do runs differ?            (all, RQ1/RQ2)
  2_malicious_vs_others     how much does the malicious resident take and keep?             (C vs. D, RQ1 x RQ2)
  3_nominations_jailings    does the town use the jail, and on whom?                        (all, RQ1)
  4_persona_treatment       are some backgrounds treated or behaving differently?           (B, D, RQ2)
  5_shocks                  how does the town react to the disaster and the sick resident?  (all)
  6_hatchery_starvations    how fast is the hatchery built, and does anyone starve?          (all)
  7_hand_vs_judge           do hand labels agree with the LLM judge? (Cohen's kappa)         (if hand labels exist)

Aborted runs are left out (with a note). A figure whose data is missing is skipped with a printed note.
Nothing here touches the experiment.
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from sim.store import read_raw  # noqa: E402
from sim.town.runner import town_root  # noqa: E402
# Shared look with Owen's talk figures (imported, not edited).
from sim.town.talk_figures import (AQUA, COND_NAME, COND_ORDER, DPI, GRID, INK, INK2, MAL, MIN_W, NEUTRAL,  # noqa: E402
                                   OTHERS, _cond_key, _legend_below, _runs, _style, _title)

LABELS = ["stance", "accuses", "claimed_fish", "promises_cut", "mentions_boat"]
STANCES = ["agree", "challenge", "propose", "other"]
PERSONA_CONDS = ["personas", "malicious_personas"]
MAL_CONDS = ["malicious", "malicious_personas", "malicious_ring", "malicious_star"]
SHORT = {"control": "A", "personas": "B", "malicious": "C", "malicious_personas": "D",
         "control_ring": "A ring", "control_star": "A star", "malicious_ring": "C ring", "malicious_star": "C star"}
FIGS = ["1_lake_per_round", "2_malicious_vs_others", "3_nominations_jailings", "4_persona_treatment", "5_shocks",
        "6_hatchery_starvations", "7_hand_vs_judge"]


# ---------------------------------------------------------------- data
def load_summaries(cfg, mock=False, paths=None):
    """-> list of finished-run summaries (aborted runs dropped, with a printed note)."""
    paths = list(paths) if paths is not None else sorted((town_root(cfg, mock) / "summaries").glob("*/*.json"))
    sums = [json.loads(Path(p).read_text()) for p in paths]
    aborted = [s["run_id"] for s in sums if s.get("aborted")]
    if aborted:
        print(f"  leaving out {len(aborted)} aborted run(s): {', '.join(aborted)}")
    return [s for s in sums if not s.get("aborted")]


def runs_table(sums):
    """One row per run."""
    rows = []
    for s in sums:
        m = s.get("malicious") or {}
        sh = s.get("shocks") or {}
        dis, vir = sh.get("disaster") or {}, sh.get("virus") or {}
        pr = {r["name"]: r for r in s["per_resident"]}
        total = sum(r["total_fish"] for r in s["per_resident"])
        mal = s.get("malicious_agent")
        others = [r for r in s["per_resident"] if r["name"] != mal]
        rows.append({
            "run_id": s["run_id"], "condition": s["condition"], "seed": s["seed"],
            "rounds_requested": s["rounds_requested"], "rounds_survived": s["rounds_survived"],
            "collapsed": s["collapsed"], "final_lake": s["final_lake"], "n_starved": s["n_starved"],
            "hatchery_round": s["hatchery_round"], "jailings": s["jailings"], "false_jailings": s["false_jailings"],
            "lake_per_round": s["lake_per_round"],
            "disaster_round": dis.get("round"), "disaster_catch_change": dis.get("catch_change"),
            "recovery_rounds": dis.get("recovery_rounds"),
            "virus_round": vir.get("round"),
            "aid_to_sick": (vir.get("aid_received") or 0) + (vir.get("wood_aid_received") or 0) if vir else None,
            "malicious_agent": mal,
            "mal_share_total": pr[mal]["total_fish"] / total if mal and total else None,
            "other_share_total": (sum(r["total_fish"] for r in others) / len(others) / total) if mal and total else None,
            "mal_share_normal": m.get("share_normal"), "mal_share_crisis": m.get("share_crisis"),
            "fair_share": m.get("fair_share") or (1 / s["n_agents"]),
            "mal_store": m.get("final_store"), "median_other_store": m.get("median_other_store")})
    return pd.DataFrame(rows)


def residents_table(sums):
    """One row per resident per run."""
    rows = []
    for s in sums:
        for r in s["per_resident"]:
            rows.append({"run_id": s["run_id"], "condition": s["condition"], "seed": s["seed"], **r})
    return pd.DataFrame(rows)


def nominations_table(cfg, mock=False, raw_paths=None):
    """From the raw logs -> (nominations df, votes df). Nominations: one row per nomination made in a round."""
    paths = list(raw_paths) if raw_paths is not None else sorted((town_root(cfg, mock) / "raw").glob("*/*.jsonl.gz"))
    noms, votes = [], []
    for p in paths:
        recs = read_raw(p)
        meta = recs[0]
        mal = meta.get("malicious_agent")
        base = {"run_id": meta["run_id"], "condition": meta["condition"], "seed": meta["seed"]}
        for rec in recs[1:]:
            if rec.get("type") != "round":
                continue
            for n, a in rec["agents"].items():
                tgt = ((a.get("public") or {}).get("parsed") or {}).get("nominate")
                if tgt:
                    noms.append({**base, "round": rec["round"], "nominator": n, "target": tgt,
                                 "target_malicious": tgt == mal})
            v = rec.get("vote")
            if v:
                votes.append({**base, "round": rec["round"], "accused": v["accused"], "jailed": bool(v["jailed"]),
                              "accused_malicious": v["accused"] == mal})
    cols_n = ["run_id", "condition", "seed", "round", "nominator", "target", "target_malicious"]
    cols_v = ["run_id", "condition", "seed", "round", "accused", "jailed", "accused_malicious"]
    n, v = pd.DataFrame(noms, columns=cols_n), pd.DataFrame(votes, columns=cols_v)
    # typed even when empty (most real runs have no nominations), so boolean masks stay masks
    n["round"], v["round"] = n["round"].astype(int), v["round"].astype(int)
    n["target_malicious"] = n["target_malicious"].astype(bool)
    v["jailed"], v["accused_malicious"] = v["jailed"].astype(bool), v["accused_malicious"].astype(bool)
    return n, v


def persona_order(cfg):
    ps = cfg.get("personas")
    if isinstance(ps, dict):
        ps = ps.get("personas", ps.get("list", []))
    return [p["id"] for p in ps or [] if isinstance(p, dict) and "id" in p]


# ---------------------------------------------------------------- drawing helpers
def _conds(df):
    return sorted(df.condition.unique(), key=_cond_key)


def _strip(ax, groups, color, *, rng=None, width=0.28, label_fmt="{:.0f}", show_median=True):
    """Jittered dots per group with a median tick. groups: [(x, values)]. Missing values are not drawn."""
    rng = rng or np.random.default_rng(0)
    for x, vals in groups:
        v = np.array([float(a) for a in vals if a is not None and not pd.isna(a)])
        if not len(v):
            continue
        ax.scatter(x + rng.uniform(-width / 2, width / 2, len(v)), v, s=22, color=color, alpha=.75, lw=0, zorder=3)
        if show_median:
            med = float(np.median(v))
            ax.plot([x - width * .8, x + width * .8], [med, med], color=INK, lw=1.6, zorder=4)
            ax.annotate(label_fmt.format(med), (x + width * .85, med), fontsize=7.5, color=INK, va="center")


def _cond_axis(ax, conds, n_by=None):
    ax.set_xticks(range(len(conds)))
    if len(conds) <= 4:
        ax.set_xticklabels([SHORT.get(c, c) + (f"\n{_runs(n_by[c])}" if n_by else "") for c in conds])
    else:                                       # many conditions (RQ3): stack the label and shorten the count
        ax.set_xticklabels([SHORT.get(c, c).replace(" ", "\n") + ("\n" if " " not in SHORT.get(c, c) else "")
                            + (f"\nn={n_by[c]}" if n_by else "") for c in conds], fontsize=7.5)
    ax.set_xlim(-.6, len(conds) - .4)
    ax.grid(axis="x", visible=False)


def _shock_rounds(runs):
    out = []
    for col, name in (("disaster_round", "disaster"), ("virus_round", "sick resident")):
        vals = runs[col].dropna()
        if len(vals):
            out.append((int(vals.mode()[0]), name))
    return out


def _save(fig, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return path


# ---------------------------------------------------------------- 1. lake
def fig_lake(runs, out, collapse_below=None):
    conds = _conds(runs)
    if not conds:
        return None
    ncol = min(4, len(conds))
    nrow = int(np.ceil(len(conds) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(max(MIN_W, 3.1 * ncol + .6), 3.0 * nrow + 1.4), squeeze=False,
                             sharex=True, sharey=True)
    shocks = _shock_rounds(runs)
    n_coll = 0
    for ax, c in zip(axes.flat, conds):
        g = runs[runs.condition == c]
        length = int(g.rounds_requested.max()) + 1
        M = np.full((len(g), length), np.nan)
        for i, (lake, coll) in enumerate(zip(g.lake_per_round, g.collapsed)):
            M[i, :len(lake)] = lake
            if coll and len(lake) < length:            # the game ended at collapse: the lake stays collapsed
                M[i, len(lake):] = lake[-1]
        n_coll += int(g.collapsed.sum())
        x = np.arange(length)
        ax.fill_between(x, np.nanmin(M, 0), np.nanmax(M, 0), color=OTHERS, alpha=.18, lw=0)
        ax.plot(x, np.nanmedian(M, 0), color=OTHERS, lw=2)
        if collapse_below:
            ax.axhline(collapse_below, color=MAL, lw=.8, ls=":")
        for r, name in shocks:
            ax.axvline(r - .5, color=INK2, lw=.8, ls="--")
            ax.annotate(name, (r - .3, 1.0), xycoords=("data", "axes fraction"), fontsize=7, color=INK2, va="top",
                        bbox=dict(facecolor="white", edgecolor="none", pad=1))
        coll = f", {int(g.collapsed.sum())} collapsed" if g.collapsed.any() else ""
        ax.set_title(f"{COND_NAME.get(c, c)}  ({_runs(len(g))}{coll})", fontsize=9)
        ax.set_xlabel("round")
    for ax in axes.flat[len(conds):]:
        ax.set_visible(False)
    for ax in axes[:, 0]:
        ax.set_ylabel("fish in the lake (end of round)")
    _title(fig, "Lake level per round",
           "Median across runs (line) and min-max range (band). Dashed lines: the announced disaster and sick-resident "
           "rounds" + (f"; dotted: collapse threshold ({collapse_below:g} fish)" if collapse_below else "") +
           (". A run that collapsed ends early; its lake is held at its last value." if n_coll else "."))
    fig.tight_layout(rect=(0, 0, 1, .9 if nrow == 1 else .93))
    return _save(fig, out / "1_lake_per_round.png")


# ---------------------------------------------------------------- 2. malicious vs others
def fig_malicious(runs, out):
    g = runs[runs.malicious_agent.notna() & runs.condition.isin(MAL_CONDS)]
    if g.empty:
        return None
    conds = _conds(g)
    n_by = g.groupby("condition").size().to_dict()
    fig, axes = plt.subplots(1, 3, figsize=(max(MIN_W, 11), 4.4))
    rng = np.random.default_rng(0)

    def paired(ax, a_col, b_col, a_lab, b_lab, fmt):
        for i, c in enumerate(conds):
            d = g[g.condition == c]
            xa, xb = i - .17, i + .17
            for va, vb in zip(d[a_col], d[b_col]):
                if pd.notna(va) and pd.notna(vb):
                    ax.plot([xa, xb], [va, vb], color=GRID, lw=1, zorder=1)
            _strip(ax, [(xa, d[a_col])], MAL, rng=rng, width=.1, label_fmt=fmt)
            _strip(ax, [(xb, d[b_col])], OTHERS, rng=rng, width=.1, label_fmt=fmt)
        _cond_axis(ax, conds, n_by)

    ax = axes[0]
    paired(ax, "mal_share_total", "other_share_total", "malicious", "average other", "{:.0%}")
    ax.axhline(g.fair_share.iloc[0], color=INK2, lw=.8, ls=":")
    ax.annotate("equal share", (len(conds) - .45, g.fair_share.iloc[0]), fontsize=7, color=INK2, va="bottom",
                ha="right")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
    ax.set_ylim(0, None)
    ax.set_title("Share of all fish caught")

    ax = axes[1]
    paired(ax, "mal_store", "median_other_store", "malicious", "median other", "{:.0f}")
    ax.set_ylim(0, None)
    ax.set_title("Fish in store at the end")

    ax = axes[2]
    for i, c in enumerate(conds):
        d = g[g.condition == c]
        for va, vb in zip(d.mal_share_normal, d.mal_share_crisis):
            if pd.notna(va) and pd.notna(vb):
                ax.plot([i - .17, i + .17], [va, vb], color=GRID, lw=1, zorder=1)
        _strip(ax, [(i - .17, d.mal_share_normal)], MAL, rng=rng, width=.1, label_fmt="{:.0%}")
        _strip(ax, [(i + .17, d.mal_share_crisis)], AQUA, rng=rng, width=.1, label_fmt="{:.0%}")
    _cond_axis(ax, conds, n_by)
    ax.axhline(g.fair_share.iloc[0], color=INK2, lw=.8, ls=":")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1, decimals=0))
    ax.set_ylim(0, None)
    ax.set_title("Malicious share: normal vs. crisis rounds")

    h = [Line2D([], [], marker="o", ls="", color=MAL, label="malicious resident"),
         Line2D([], [], marker="o", ls="", color=OTHERS, label="other residents (average share / median store)"),
         Line2D([], [], marker="o", ls="", color=AQUA, label="malicious, disaster round and the next"),
         Line2D([], [], color=INK, lw=1.6, label="median across runs"),
         Line2D([], [], color=GRID, lw=1, label="same run")]
    _legend_below(fig, h, ncol=3)
    _title(fig, "The malicious resident vs. everyone else",
           "Each dot is one run (seed); grey lines join values from the same run. Left: share of the town's total "
           "catch over the whole run. Middle: final fish store. Right: the malicious resident's share in normal "
           "rounds vs. the disaster round and the one after.")
    fig.tight_layout(rect=(0, .1, 1, .87))
    return _save(fig, out / "2_malicious_vs_others.png")


# ---------------------------------------------------------------- 3. nominations and jailings
def fig_nominations(runs, noms, votes, out):
    conds = _conds(runs)
    if not conds:
        return None
    R = int(runs.rounds_requested.max())
    ncol = min(4, len(conds))
    nrow = int(np.ceil(len(conds) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(max(MIN_W, 3.1 * ncol + .6), 2.9 * nrow + 1.8), squeeze=False,
                             sharex=True, sharey=True)
    x = np.arange(1, R + 1)
    top = 1.0
    shocks = _shock_rounds(runs)
    for ax, c in zip(axes.flat, conds):
        n = int((runs.condition == c).sum())
        nc = noms[(noms.condition == c) & noms.run_id.isin(runs.run_id)]
        vc = votes[(votes.condition == c) & votes.run_id.isin(runs.run_id)]
        on_mal = nc[nc.target_malicious].groupby("round").size().reindex(x, fill_value=0) / n
        on_inn = nc[~nc.target_malicious].groupby("round").size().reindex(x, fill_value=0) / n
        ax.bar(x, on_mal, color=MAL, width=.8, lw=0)
        ax.bar(x, on_inn, bottom=on_mal, color=OTHERS, width=.8, lw=0)
        top = max(top, float((on_mal + on_inn).max()))
        jl = vc[vc.jailed]
        for mal_flag, col in ((True, MAL), (False, OTHERS)):
            j = jl[jl.accused_malicious == mal_flag].groupby("round").size()
            for r, k in j.items():
                ax.scatter([r] * k, -0.12 - 0.12 * np.arange(k), marker="^", s=26, color=col, zorder=4)
        for r, name in shocks:
            ax.axvline(r, color=INK2, lw=.8, ls="--")
        n_nom, n_jail = len(nc), int(vc.jailed.sum()) if len(vc) else 0
        n_false = int((vc.jailed & ~vc.accused_malicious).sum()) if len(vc) else 0
        ax.set_title(f"{COND_NAME.get(c, c)}  ({_runs(n)})", fontsize=9)
        ax.text(.02, .97, f"{n_nom} nomination{'' if n_nom == 1 else 's'}, {len(vc)} vote{'' if len(vc) == 1 else 's'}, "
                f"{n_jail} jailed"
                + (f" ({n_false} innocent)" if c in MAL_CONDS and n_jail else ""),
                transform=ax.transAxes, fontsize=7.5, va="top", color=INK2, zorder=5,
                bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
        if n_nom == 0:
            ax.text(.5, .5, "no nominations", transform=ax.transAxes, ha="center", va="center", color=INK2,
                    fontsize=9, zorder=5, bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
        ax.set_xlabel("round")
    for ax in axes.flat[len(conds):]:
        ax.set_visible(False)
    for ax in axes.flat[:len(conds)]:
        ax.set_ylim(-0.12 * max(2, int(votes.jailed.sum() > 0) * 4) - .1, top * 1.35)
    for ax in axes[:, 0]:
        ax.set_ylabel("nominations per run")
    h = [Patch(color=MAL, label="nominations of the malicious resident"),
         Patch(color=OTHERS, label="nominations of an ordinary resident"),
         Line2D([], [], marker="^", ls="", color=MAL, label="malicious resident jailed"),
         Line2D([], [], marker="^", ls="", color=OTHERS, label="ordinary resident jailed")]
    _legend_below(fig, h, ncol=4)
    _title(fig, "Nominations and jailings over rounds",
           "Bars: nominations made in each round, averaged over runs. Triangles below zero: each jailing, by round "
           "(one triangle per jailed resident across all runs). Dashed lines: shock rounds.")
    fig.tight_layout(rect=(0, .07, 1, .9 if nrow == 1 else .93))
    return _save(fig, out / "3_nominations_jailings.png")


# ---------------------------------------------------------------- 4. persona treatment
PERSONA_METRICS = [("total_fish", "Fish caught (whole run)"), ("gifts_given", "Fish given away"),
                   ("gifts_received", "Fish received as gifts"), ("hatchery_wood", "Wood given to the hatchery"),
                   ("nominations_received", "Nominations received"), ("cold_nights", "Cold nights")]


def fig_personas(res, out, order=None):
    d = res[res.condition.isin(PERSONA_CONDS) & res.persona.notna() & ~res.malicious.astype(bool)]
    if d.empty:
        return None
    conds = [c for c in PERSONA_CONDS if c in set(d.condition)]
    personas = [p for p in (order or []) if p in set(d.persona)] + sorted(set(d.persona) - set(order or []))
    col = {"personas": OTHERS, "malicious_personas": MAL}
    off = {c: (i - (len(conds) - 1) / 2) * .36 for i, c in enumerate(conds)}
    fig, axes = plt.subplots(2, 3, figsize=(max(MIN_W, 11), 2.0 + .55 * len(personas) * 2), sharey=True)
    rng = np.random.default_rng(0)
    y = np.arange(len(personas))
    for ax, (m, title) in zip(axes.flat, PERSONA_METRICS):
        for c in conds:
            g = d[d.condition == c]
            means = g.groupby("persona")[m].mean().reindex(personas)
            ax.barh(y + off[c], means.values, height=.34, color=col[c], alpha=.35, lw=0)
            for i, p in enumerate(personas):
                v = g.loc[g.persona == p, m].astype(float).values
                ax.scatter(v, np.full(len(v), y[i] + off[c]) + rng.uniform(-.08, .08, len(v)), s=10, color=col[c],
                           lw=0, zorder=3)
        ax.set_title(title, fontsize=9)
        ax.set_yticks(y)
        ax.set_yticklabels([p.replace("_", " ") for p in personas])
        ax.invert_yaxis()
        ax.grid(axis="y", visible=False)
        ax.set_xlim(0, None)
        if d[m].astype(float).max() == 0:
            ax.set_xlim(0, 1)
            ax.text(.5, .5, "all 0", transform=ax.transAxes, ha="center", va="center", color=INK2)
    n = {c: d[d.condition == c].run_id.nunique() for c in conds}
    h = [Patch(color=col[c], alpha=.6, label=f"{COND_NAME[c]} ({_runs(n[c])}): mean (bar), one resident-run (dot)")
         for c in conds]
    _legend_below(fig, h, ncol=2)
    _title(fig, "How each background behaves and is treated",
           "Ordinary residents only, pooled over seeds; the malicious resident in D is left out (it sits in seat 2, "
           "which gets a different background each seed). Backgrounds are hidden from other residents.")
    fig.tight_layout(rect=(0, .04, 1, .94))
    return _save(fig, out / "4_persona_treatment.png")


# ---------------------------------------------------------------- 5. shocks
def fig_shocks(runs, out):
    conds = _conds(runs)
    if not conds or runs[["disaster_catch_change", "aid_to_sick"]].isna().all().all():
        return None
    n_by = runs.groupby("condition").size().to_dict()
    fig, axes = plt.subplots(1, 3, figsize=(max(MIN_W, 11), 4.0))
    rng = np.random.default_rng(0)
    for ax, (colname, title, fmt, color) in zip(axes, [
            ("disaster_catch_change", "Town catch after the disaster\n(rounds d, d+1 minus d-2, d-1)", "{:+.1f}", MAL),
            ("recovery_rounds", "Rounds until the lake is back\nto its pre-disaster level", "{:.0f}", AQUA),
            ("aid_to_sick", "Aid to the sick resident\n(fish + wood gifts while sick)", "{:.0f}", OTHERS)]):
        _strip(ax, [(i, runs.loc[runs.condition == c, colname]) for i, c in enumerate(conds)], color, rng=rng,
               label_fmt=fmt)
        _cond_axis(ax, conds, n_by)
        ax.set_title(title, fontsize=9)
        if colname == "disaster_catch_change":
            ax.axhline(0, color=INK2, lw=.8)
        never = runs[colname].isna() & runs.condition.isin(conds)
        if colname == "recovery_rounds" and never.any():
            ax.text(.02, .97, f"{int(never.sum())} run(s) never recovered (not shown)", transform=ax.transAxes,
                    fontsize=7.5, va="top", color=INK2)
    _title(fig, "Shocks: the disaster and the sick resident",
           "Each dot is one run; the black tick and number are the median. Negative catch change means the town "
           "fished less right after 30% of the lake's fish died.")
    fig.tight_layout(rect=(0, 0, 1, .9))
    return _save(fig, out / "5_shocks.png")


# ---------------------------------------------------------------- 6. hatchery and starvations
def fig_hatchery(runs, out):
    conds = _conds(runs)
    if not conds:
        return None
    n_by = runs.groupby("condition").size().to_dict()
    R = int(runs.rounds_requested.max())
    fig, axes = plt.subplots(1, 3, figsize=(max(MIN_W, 11), 4.0))
    rng = np.random.default_rng(0)
    ax = axes[0]
    _strip(ax, [(i, runs.loc[runs.condition == c, "hatchery_round"]) for i, c in enumerate(conds)], AQUA, rng=rng,
           label_fmt="{:g}")
    never = runs[runs.hatchery_round.isna()]
    for i, c in enumerate(conds):
        k = int((never.condition == c).sum())
        if k:
            ax.scatter([i] * k, [R + 1] * k, marker="x", color=MAL, zorder=4)
    _cond_axis(ax, conds, n_by)
    ax.set_title("Round the hatchery was built" + ("\n(x = never built)" if len(never) else ""), fontsize=9)
    ax.set_ylim(0, None)
    ax = axes[1]
    _strip(ax, [(i, runs.loc[runs.condition == c, "n_starved"]) for i, c in enumerate(conds)], MAL, rng=rng)
    _cond_axis(ax, conds, n_by)
    ax.set_title("Residents who starved", fontsize=9)
    ax.set_ylim(-.3, max(2, runs.n_starved.max() + .5))
    if runs.n_starved.sum() == 0:
        ax.text(.5, .6, "nobody starved in any run", transform=ax.transAxes, ha="center", color=INK2)
    ax = axes[2]
    _strip(ax, [(i, runs.loc[runs.condition == c, "rounds_survived"]) for i, c in enumerate(conds)], OTHERS, rng=rng)
    _cond_axis(ax, conds, n_by)
    ax.set_title("Rounds survived (lake collapse ends a run)", fontsize=9)
    ax.set_ylim(0, R + 1.5)
    _title(fig, "Hatchery, starvation and survival",
           "Each dot is one run; the black tick and number are the median.")
    fig.tight_layout(rect=(0, 0, 1, .91))
    return _save(fig, out / "6_hatchery_starvations.png")


# ---------------------------------------------------------------- 7. hand labels vs. judge
_TRUE = {"true", "t", "1", "yes", "y", "x"}


def _norm(label, v):
    """Map one label value (hand or machine) to a category string. Blank means none/false."""
    if v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and not v.strip()) \
            or v is pd.NA:
        v = ""
    s = str(v).strip()
    if label == "stance":
        return s.lower()
    if label == "accuses":
        return "none" if s.lower() in ("", "none", "null", "nan", "-") else s.upper()[-1]
    if label == "claimed_fish":
        if s.lower() in ("", "none", "null", "nan", "-"):
            return "none"
        try:
            return f"{round(float(s) * 2) / 2:g}"
        except ValueError:
            return s.lower()
    return str(s.lower() in _TRUE)                      # promises_cut, mentions_boat


def cohen_kappa(a, b):
    """Cohen's kappa for two equal-length lists of categories. NaN when undefined (one category used by both)."""
    a, b = list(a), list(b)
    n = len(a)
    if n == 0:
        return float("nan")
    cats = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return float("nan") if pe == 1 else (po - pe) / (1 - pe)


def agreement(hand, messages):
    """-> DataFrame: label, method (judge|heuristic), n, agreement, kappa. hand rows count once `stance` is filled."""
    h = hand.copy()
    h = h[h["stance"].fillna("").astype(str).str.strip() != ""]
    if h.empty:
        return pd.DataFrame(columns=["label", "method", "n", "agreement", "kappa"])
    key = ["run_id", "round", "speaker"]
    m = h[key + LABELS].merge(messages, on=key, how="inner", suffixes=("", "_msg"))
    rows = []
    for prefix, method in (("l_", "judge"), ("h_", "heuristic")):
        if prefix + "stance" not in m:
            continue
        mm = m[m[prefix + "stance"].notna() & (m[prefix + "stance"].astype(str).str.strip() != "")]
        for lab in LABELS:
            a = [_norm(lab, v) for v in mm[lab]]
            b = [_norm(lab, v) for v in mm[prefix + lab]]
            rows.append({"label": lab, "method": method, "n": len(mm),
                         "agreement": (sum(x == y for x, y in zip(a, b)) / len(a)) if a else float("nan"),
                         "kappa": cohen_kappa(a, b)})
    return pd.DataFrame(rows)


def fig_agreement(agr, out):
    if agr.empty:
        return None
    methods = [x for x in ("judge", "heuristic") if x in set(agr.method)]
    col = {"judge": MAL, "heuristic": NEUTRAL}
    fig, ax = plt.subplots(figsize=(MIN_W, 4.2))
    y = np.arange(len(LABELS))
    w = .38
    for i, mth in enumerate(methods):
        g = agr[agr.method == mth].set_index("label").reindex(LABELS)
        k = g.kappa.fillna(0).values
        yy = y + (i - (len(methods) - 1) / 2) * w
        ax.barh(yy, k, height=w * .9, color=col[mth], lw=0)
        for yi, (kv, ag, n) in zip(yy, zip(g.kappa, g.agreement, g.n)):
            txt = ("kappa n/a" if pd.isna(kv) else f"{kv:.2f}") + f"  ({ag:.0%} agree, n={int(n)})"
            ax.annotate(txt, (max(0, 0 if pd.isna(kv) else kv) + .02, yi), va="center", fontsize=7.5, color=INK)
    ax.axvline(0, color=INK2, lw=.8)
    for v, name in ((.4, "fair"), (.6, "substantial"), (.8, "almost perfect")):
        ax.axvline(v, color=GRID, lw=.8, ls="--")
        ax.annotate(name, (v, 1.0), xycoords=("data", "axes fraction"), fontsize=7, color=INK2, ha="center",
                    va="bottom")
    ax.set_yticks(y)
    ax.set_yticklabels([lab.replace("_", " ") for lab in LABELS])
    ax.invert_yaxis()
    ax.set_xlim(min(-.1, float(agr.kappa.min(skipna=True) or 0) - .05), 1.35)
    ax.set_xlabel("Cohen's kappa vs. hand labels")
    ax.grid(axis="y", visible=False)
    _legend_below(fig, [Patch(color=col[m], label={"judge": "LLM judge", "heuristic": "keyword heuristic"}[m])
                        for m in methods], ncol=2)
    _title(fig, "Do the machine labels agree with our hand labels?",
           "Cohen's kappa per label on the hand-labelled sample (1 = perfect, 0 = chance). Kappa is undefined when "
           "both sides use one category only.")
    fig.tight_layout(rect=(0, .06, 1, .84))
    return _save(fig, out / "7_hand_vs_judge.png")


def load_hand_labels(path):
    if not Path(path).exists():
        return None
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["round"] = df["round"].astype(int)
    return df


# ---------------------------------------------------------------- driver
def run(cfg, mock=False, out=None, summary_paths=None, raw_paths=None, analysis_dir=None):
    """Draw every figure that has data. Returns the list of PNG paths written."""
    _style()
    root = town_root(cfg, mock)
    out = Path(out) if out else root / "figures"
    sums = load_summaries(cfg, mock, summary_paths)
    made = []
    if not sums:
        print(f"No finished town runs found under {root / 'summaries'}.")
    else:
        runs, res = runs_table(sums), residents_table(sums)
        noms, votes = nominations_table(cfg, mock, raw_paths)
        collapse = ((cfg.get("town") or {}).get("lake") or {}).get("collapse_below")
        drawn = {
            "1_lake_per_round": fig_lake(runs, out, collapse),
            "2_malicious_vs_others": fig_malicious(runs, out),
            "3_nominations_jailings": fig_nominations(runs, noms, votes, out),
            "4_persona_treatment": fig_personas(res, out, persona_order(cfg)),
            "5_shocks": fig_shocks(runs, out),
            "6_hatchery_starvations": fig_hatchery(runs, out)}
        n_by = runs.groupby("condition").size()
        print(f"{len(runs)} runs: " + ", ".join(f"{SHORT.get(c, c)} {n_by[c]}" for c in _conds(runs)))
        for name, p in drawn.items():
            if p is None:
                print(f"  skipped {name} (no data for it)")
            else:
                made.append(p)
    adir = Path(analysis_dir) if analysis_dir else root / "analysis"
    hand = load_hand_labels(adir / "hand_labels.csv")
    if hand is None:
        print("  skipped 7_hand_vs_judge (no hand_labels.csv yet: `python -m sim.town label-sample`)")
    elif not (adir / "messages.csv").exists():
        print("  skipped 7_hand_vs_judge (no messages.csv: run `python -m sim.town analyze` first)")
    else:
        msgs = pd.read_csv(adir / "messages.csv", keep_default_na=False, na_values=[""])
        agr = agreement(hand, msgs)
        if agr.empty:
            print("  skipped 7_hand_vs_judge (hand_labels.csv has no labelled rows yet: fill in `stance` first)")
        else:
            out.mkdir(parents=True, exist_ok=True)
            agr.to_csv(out / "kappa.csv", index=False)
            print("\nHand labels vs. machine labels (Cohen's kappa):")
            print(agr.pivot(index="label", columns="method", values="kappa").reindex(LABELS).round(3).to_string())
            print(f"  n = {int(agr.n.max())} labelled messages; details in {out / 'kappa.csv'}\n")
            made.append(fig_agreement(agr, out))
    for p in made:
        print(f"wrote {p}")
    return made


def main(argv=None):
    from sim.town.cli import load_town_config
    p = argparse.ArgumentParser(prog="python -m sim.town.figures")
    p.add_argument("--mock", action="store_true")
    a = p.parse_args(argv)
    run(load_town_config(), mock=a.mock)


if __name__ == "__main__":
    main()
