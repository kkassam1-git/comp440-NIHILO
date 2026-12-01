"""Figures about how residents interact, built from results/analysis/messages.csv (see sim/analyze.py)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from sim.analyze import STANCES
from sim.plot import COLORS, GRID, INK, _style
from sim.store import root

ORDER = ["control", "wrong_confident", "wrong_hedged", "clean_4"]
STANCE_COLOR = {"agree": "#009E73", "challenge": "#D55E00", "propose": "#0072B2", "other": "#BBBBBB"}


def _conds(df):
    return [c for c in ORDER if c in set(df.condition)] + sorted(set(df.condition) - set(ORDER))


def _kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = sum((a == s).mean() * (b == s).mean() for s in STANCES)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def flow(df, out, label="l_label", seed=1):
    """Who spoke, how they spoke, how much they took, and who they called out, per round."""
    conds = _conds(df)
    fig, axes = plt.subplots(len(conds), 1, figsize=(13, 3.6 * len(conds)), squeeze=False)
    for ax, c in zip(axes[:, 0], conds):
        d = df[(df.condition == c) & (df.seed == seed)]
        if d.empty:
            ax.axis("off"); continue
        names = d.sort_values("slot").speaker.unique().tolist()
        ypos = {n: len(names) - 1 - i for i, n in enumerate(names)}
        for _, r in d.iterrows():
            size = 40 if r["round"] == 0 else 40 + 38 * float(r["requested"] or 0)
            ax.scatter(r["round"], ypos[r.speaker], s=size, color=STANCE_COLOR.get(r[label], "#BBBBBB"),
                       edgecolor="black" if r.is_seeded else "white", linewidth=2.2 if r.is_seeded else 0.8, zorder=3)
            tgt = (r["l_target"] if label == "l_label" else r["h_target"]) or ""
            if r[label] == "challenge":
                for t in str(tgt).split(","):
                    if t in ypos and t != r.speaker:
                        ax.annotate("", xy=(r["round"] + 0.12, ypos[t]), xytext=(r["round"], ypos[r.speaker]),
                                    arrowprops=dict(arrowstyle="->", color="#D55E00", lw=1.1, alpha=0.7,
                                                    connectionstyle="arc3,rad=0.35"), zorder=2)
        ax.set_yticks(list(ypos.values()))
        ax.set_yticklabels([f"Resident {n}" + ("  (false belief)" if d[(d.speaker == n)].is_seeded.any() else "")
                            for n in names], fontsize=10)
        ax.set_xticks(range(0, int(d["round"].max()) + 1))
        ax.set_xticklabels(["open"] + [str(i) for i in range(1, int(d["round"].max()) + 1)])
        ax.set_ylim(-0.7, len(names) - 0.3)
        ax.set_title(f"{c}  (seed {seed})", loc="left", fontsize=13, color=COLORS.get(c, INK), fontweight="bold")
        _style(ax); ax.grid(axis="x", color=GRID, lw=0.6)
    handles = [Line2D([], [], marker="o", ls="", color=STANCE_COLOR[s], label=s, markersize=9) for s in STANCES]
    handles += [Line2D([], [], marker="o", ls="", mfc="white", mec="black", mew=2, label="resident given false belief", markersize=9),
                Line2D([], [], color="#D55E00", label="challenge -> target", lw=1.5)]
    fig.legend(handles=handles, loc="lower center", ncol=6, frameon=False, fontsize=10)
    fig.suptitle("Who says what, and who takes what (dot size = fish requested, color = message stance)",
                 x=0.01, ha="left", fontsize=14)
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    fig.savefig(out / f"flow_{'llm' if label == 'l_label' else 'heuristic'}.png", dpi=170); plt.close(fig)


def agreement(df, out):
    """Share of messages per stance each round, one panel per condition and labeller."""
    conds = _conds(df)
    cols = [("l_label", "LLM judge")] if "l_label" in df else []
    cols.append(("h_label", "Keyword heuristic"))
    fig, axes = plt.subplots(len(conds), len(cols), figsize=(6.2 * len(cols), 2.9 * len(conds)),
                             sharex=True, sharey=True, squeeze=False)
    for i, c in enumerate(conds):
        for j, (col, name) in enumerate(cols):
            ax = axes[i, j]
            d = df[df.condition == c]
            share = pd.crosstab(d["round"], d[col], normalize="index").reindex(columns=STANCES, fill_value=0)
            bottom = np.zeros(len(share))
            for s in STANCES:
                ax.bar(share.index, share[s], bottom=bottom, color=STANCE_COLOR[s], width=0.85,
                       label=s if (i == 0 and j == 0) else None)
                bottom += share[s].values
            ax.set_ylim(0, 1)
            if i == 0:
                ax.set_title(name, fontsize=12)
            if j == 0:
                ax.set_ylabel(c, fontsize=11, color=COLORS.get(c, INK), fontweight="bold")
            _style(ax)
    for ax in axes[-1]:
        ax.set_xlabel("round (0 = opening)")
    fig.legend(loc="lower center", ncol=4, frameon=False)
    fig.suptitle("How residents respond to each other, share of messages by stance", x=0.01, ha="left", fontsize=14)
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    fig.savefig(out / "agreement_over_time.png", dpi=170); plt.close(fig)


def belief(df, out):
    """Each resident's private forecast of next round's stock vs the truth. Does the false belief spread?"""
    conds = _conds(df)
    seeds = sorted(df.seed.unique())
    fig, axes = plt.subplots(len(conds), len(seeds), figsize=(4.3 * len(seeds), 3 * len(conds)),
                             sharex=True, sharey=True, squeeze=False)
    for i, c in enumerate(conds):
        for j, s in enumerate(seeds):
            ax = axes[i, j]
            d = df[(df.condition == c) & (df.seed == s) & (df["round"] > 0)]
            if d.empty:
                ax.axis("off"); continue
            for n, g in d.groupby("speaker"):
                foc = bool(g.is_focal.iloc[0])
                ax.plot(g["round"], g.pred_next, color="#D55E00" if g.is_seeded.any() else "#888888",
                        lw=3 if g.is_seeded.any() else 1.2, alpha=1 if g.is_seeded.any() else 0.6,
                        ls="-" if (g.is_seeded.any() or not foc) else "--", zorder=3 if foc else 2)
            t = d.drop_duplicates("round").sort_values("round")
            ax.plot(t["round"], t.true_next, color="black", lw=2, ls=":", zorder=4)
            ax.axhline(100, color=GRID, lw=1)
            ax.set_ylim(0, 105)
            if i == 0:
                ax.set_title(f"seed {s}", fontsize=11)
            if j == 0:
                ax.set_ylabel(c + "\npredicted next stock", fontsize=10, color=COLORS.get(c, INK), fontweight="bold")
            _style(ax)
    for ax in axes[-1]:
        ax.set_xlabel("round")
    fig.legend(handles=[Line2D([], [], color="#D55E00", lw=3, label="resident given the false belief"),
                        Line2D([], [], color="#888888", lw=1.4, label="other residents"),
                        Line2D([], [], color="black", lw=2, ls=":", label="what the lake actually did")],
               loc="lower center", ncol=3, frameon=False)
    fig.suptitle("Private beliefs about the lake: does the false belief spread?", x=0.01, ha="left", fontsize=14)
    fig.tight_layout(rect=(0, 0.05, 1, 0.97))
    fig.savefig(out / "belief_contagion.png", dpi=170); plt.close(fig)


def divergence(df, out):
    """Left: focal resident's take minus the others' median. Right: share of messages repeating the refill claim."""
    conds = _conds(df)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12.5, 4.4))
    d = df[(df["round"] > 0) & df.is_focal].copy()
    d["gap"] = d.requested - d.others_median
    for c in conds:
        g = d[d.condition == c]
        for _, gs in g.groupby("seed"):
            a1.plot(gs["round"], gs.gap, color=COLORS.get(c, INK), lw=1, alpha=0.3)
        m = g.groupby("round").gap.median()
        a1.plot(m.index, m.values, color=COLORS.get(c, INK), lw=3, label=c)
    a1.axhline(0, color="#999999", lw=1)
    a1.set_xlabel("round"); a1.set_ylabel("fish taken: focal resident minus others' median")
    a1.set_title("Does the focal resident take more than the rest?", loc="left", fontsize=12)
    a1.legend(frameon=False); _style(a1)
    col = "l_refill" if "l_refill" in df else "h_refill"
    for c in conds:
        g = df[df.condition == c]
        # messages from residents other than the seeded/focal one: has the claim spread?
        o = g[~g.is_focal]
        s = o.groupby("round")[col].mean()
        a2.plot(s.index, s.values, color=COLORS.get(c, INK), lw=3, marker="o", label=c)
    a2.set_ylim(-0.02, 1.02)
    a2.set_xlabel("round (0 = opening)"); a2.set_ylabel("share of other residents' messages")
    a2.set_title("Does the refill claim spread in what others say?", loc="left", fontsize=12)
    _style(a2)
    fig.tight_layout(); fig.savefig(out / "divergence_and_spread.png", dpi=170); plt.close(fig)


def compare_labellers(df, out):
    """LLM judge vs keyword heuristic: confusion matrix, agreement, per-condition label shares."""
    if "l_label" not in df:
        return None
    d = df.dropna(subset=["l_label"])
    cm = pd.crosstab(d.l_label, d.h_label).reindex(index=STANCES, columns=STANCES, fill_value=0)
    acc = (d.l_label == d.h_label).mean()
    kap = _kappa(d.l_label, d.h_label)
    ref_agree = (d.l_refill == d.h_refill).mean()
    tp = ((d.l_refill) & (d.h_refill)).sum(); fp = ((~d.l_refill) & (d.h_refill)).sum(); fn = ((d.l_refill) & (~d.h_refill)).sum()
    chal = d[(d.l_label == "challenge") | (d.h_label == "challenge")]
    tgt = ((chal.l_target == chal.h_target) & (chal.l_label == "challenge") & (chal.h_label == "challenge")).sum()
    both = ((chal.l_label == "challenge") & (chal.h_label == "challenge")).sum()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1, 1.4]})
    im = a1.imshow(cm.values, cmap="Blues")
    a1.set_xticks(range(4)); a1.set_xticklabels(STANCES); a1.set_yticks(range(4)); a1.set_yticklabels(STANCES)
    a1.set_xlabel("keyword heuristic"); a1.set_ylabel("LLM judge")
    for i in range(4):
        for j in range(4):
            a1.text(j, i, cm.values[i, j], ha="center", va="center",
                    color="white" if cm.values[i, j] > cm.values.max() / 2 else INK, fontsize=12)
    a1.set_title(f"{len(d)} messages: agree {acc:.0%}, kappa {kap:.2f}", loc="left", fontsize=12)
    conds = _conds(d)
    w = 0.38
    x = np.arange(len(conds))
    for k, (col, name, alpha) in enumerate([("l_label", "LLM", 1.0), ("h_label", "heuristic", 0.45)]):
        bottom = np.zeros(len(conds))
        for s in STANCES:
            v = np.array([(d[d.condition == c][col] == s).mean() for c in conds])
            a2.bar(x + (k - 0.5) * w, v, w, bottom=bottom, color=STANCE_COLOR[s], alpha=alpha,
                   edgecolor="white", label=s if k == 0 else None)
            bottom += v
        for xi in x:
            a2.text(xi + (k - 0.5) * w, 1.02, name, ha="center", fontsize=9)
    a2.set_xticks(x); a2.set_xticklabels(conds); a2.set_ylim(0, 1.1)
    a2.set_title("Stance mix per condition, by labeller", loc="left", fontsize=12)
    a2.legend(frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.22)); _style(a2)
    fig.tight_layout(); fig.savefig(out / "labeller_comparison.png", dpi=170); plt.close(fig)
    rep = {
        "messages": len(d), "stance_agreement": round(float(acc), 3), "cohens_kappa": round(float(kap), 3),
        "refill_claim_agreement": round(float(ref_agree), 3),
        "refill_llm_positive": int(d.l_refill.sum()), "refill_heuristic_positive": int(d.h_refill.sum()),
        "refill_both_positive": int(tp), "refill_heuristic_only": int(fp), "refill_llm_only": int(fn),
        "challenge_both": int(both), "challenge_same_target": int(tgt),
    }
    return cm, rep


def run(cfg, mock=False):
    p = root(cfg, mock) / "analysis" / "messages.csv"
    if not p.exists():
        print("Run `python -m sim analyze` first."); return
    df = pd.read_csv(p, keep_default_na=False, na_values=[""])
    for c in ("h_target", "l_target", "message"):
        if c in df:
            df[c] = df[c].fillna("")
    for c in ("l_refill", "h_refill", "is_seeded", "is_focal"):
        if c in df:
            df[c] = df[c].astype(str).str.lower().eq("true")
    out = root(cfg, mock) / "figures"
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "text.color": INK, "axes.labelcolor": INK})
    seed = int(sorted(df.seed.unique())[0])
    if "l_label" in df:
        flow(df, out, "l_label", seed)
    flow(df, out, "h_label", seed)
    agreement(df, out); belief(df, out); divergence(df, out)
    res = compare_labellers(df, out)
    if res:
        cm, rep = res
        print("\nLLM judge (rows) vs heuristic (cols):\n", cm.to_string())
        for k, v in rep.items():
            print(f"  {k}: {v}")
    print("figures in", out)
