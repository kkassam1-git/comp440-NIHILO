import json, glob, sys
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
R = sys.argv[1]; OUT = sys.argv[2]
OR, BL, INK, MUTE, GRID = "#F07D3A", "#2B7BD6", "#1B1F27", "#6B7280", "#E6E6E6"
plt.rcParams.update({"font.size": 18, "axes.edgecolor": "#BBBBBB", "axes.labelcolor": INK, "xtick.color": INK,
    "ytick.color": MUTE, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "axes.axisbelow": True, "axes.titlesize": 20, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 14})
runs = pd.read_csv(f"{R}/results/town/town_runs.csv")
talk = pd.read_csv(f"{R}/results/town/analysis/runs_talk.csv")
msgs = pd.read_csv(f"{R}/results/town/analysis/messages.csv")
res = []
for f in glob.glob(f"{R}/results/town/summaries/*/*.json"):
    s = json.load(open(f))
    if s.get("mock"): continue
    for r in s["per_resident"]: res.append(dict(r, condition=s["condition"], seed=s["seed"]))
res = pd.DataFrame(res)
def save(fig, name): fig.savefig(f"{OUT}/{name}.png", dpi=200, facecolor="white"); plt.close(fig); print(name)

# 1. RQ1 paired by seed: Gini and final lake, A vs C
p = runs.pivot_table(index="seed", columns="condition", values=["gini", "final_lake"])
fig, axs = plt.subplots(1, 2, figsize=(10.52, 4.55), constrained_layout=True)
for ax, m, title, lab in [(axs[0], "gini", "Inequality of final stores (Gini)", "{:.2f}"), (axs[1], "final_lake", "Fish left in the lake, day 25", "{:.0f}")]:
    a, c = p[m]["control"], p[m]["malicious"]
    for s in p.index: ax.plot([0, 1], [a[s], c[s]], color="#C9CED6", lw=1.6, zorder=1)
    ax.scatter([0]*8, a, color=BL, s=70, zorder=2); ax.scatter([1]*8, c, color=OR, s=70, zorder=2)
    for x, v, col in [(0, a.median(), BL), (1, c.median(), OR)]:
        ax.plot([x-.12, x+.12], [v, v], color=INK, lw=3, zorder=3)
        ax.text(x+(.17 if x else -.17), v, lab.format(v), ha="left" if x else "right", va="center", fontsize=20, fontweight="bold", color=INK)
    ax.set_xticks([0, 1], ["A  control", "C  malicious"]); ax.set_xlim(-.6, 1.6); ax.set_title(title)
    n = int(((c - a) > 0).sum() if m == "gini" else ((c - a) < 0).sum())
    ax.text(.5, -.2, f"{'higher' if m=='gini' else 'lower'} in C for {n} of 8 seeds", transform=ax.transAxes, ha="center", fontsize=18, color=MUTE)
axs[0].set_ylim(0, 0.9)
save(fig, "rq1_paired")

# 2. What ordinary residents say: share of messages that challenge someone
mm = msgs[msgs.condition.isin(["control", "personas", "malicious", "malicious_personas"])].copy()
mm["grp"] = np.where(mm.is_malicious, "malicious resident (C, D)", np.where(mm.condition.str.startswith("malicious"), "others in C and D", "everyone in A and B"))
order = ["everyone in A and B", "others in C and D", "malicious resident (C, D)"]
ct = pd.crosstab(mm.grp, mm.l_stance, normalize="index").reindex(order)
cols = [("challenge", OR, "challenge"), ("agree", "#9AA3AF", "agree"), ("propose", BL, "propose"), ("other", "#D7DBE0", "other")]
fig, ax = plt.subplots(figsize=(9.92, 3.8), constrained_layout=True)
left = np.zeros(3)
for k, col, lab in cols:
    v = ct.get(k, pd.Series(0, index=order)).values
    ax.barh(range(3), v, left=left, color=col, height=.62, label=lab)
    for i, (l, w) in enumerate(zip(left, v)):
        if w >= .07: ax.text(l + w/2, i, f"{w:.0%}", ha="center", va="center", fontsize=18, color="white" if k in ("challenge", "propose") else INK, fontweight="bold")
    left += v
ax.set_yticks(range(3), order); ax.invert_yaxis(); ax.set_xlim(0, 1); ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.grid(axis="y", visible=False); fig.legend(ncol=4, loc="outside upper center", frameon=False, fontsize=18)
ax.set_xlabel("share of public messages (judge labels, conditions A–D)")
save(fig, "stance_mix")

# 3. Promises vs catch: malicious resident, C seed 7
cs = msgs[(msgs.condition == "malicious") & (msgs.seed == 7)]
mal = cs[cs.is_malicious].sort_values("round"); oth = cs[~cs.is_malicious].groupby("round").actual_fish.median()
fig, ax = plt.subplots(figsize=(10.08, 4.03), constrained_layout=True)
ax.plot(mal["round"], mal.actual_fish, color=OR, lw=2.6, label="malicious resident's catch")
ax.plot(oth.index, oth.values, color=BL, lw=2.6, label="median of the other 7")
pr = mal[mal.l_promises_cut == True]
ax.scatter(pr["round"], pr.actual_fish, s=110, color=INK, zorder=3, label="promises to cut back (that day)")
ax.axhline(25/8, color=MUTE, ls=":", lw=1.5); ax.text(25.3, 25/8, "fair share\n≈3 a day", va="center", fontsize=16, color=MUTE)
ax.set_xlim(0.5, 28.5); ax.set_ylim(0, 25); ax.set_yticks([0,5,10,15,20]); ax.set_yticks([0,5,10,15,20]); ax.set_xlabel("day"); ax.set_ylabel("fish caught")
ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=17)
save(fig, "promises_c7")

# 4. Networks: call-outs, aid to the sick, malicious store
nets = [("", "all"), ("_ring", "ring"), ("_star", "star")]
fig, axs = plt.subplots(1, 3, figsize=(11.28, 4.9), constrained_layout=True)
def strip(ax, vals, col, fmt, above=0):
    for i, v in enumerate(vals):
        ax.scatter(np.full(len(v), i) + np.random.default_rng(i).uniform(-.12, .12, len(v)), v, color=col, s=55, alpha=.85, zorder=2)
        md = np.median(v); ax.plot([i-.22, i+.22], [md, md], color=INK, lw=3, zorder=3)
        if above: ax.text(i, md+above, fmt.format(md), ha="center", va="bottom", fontsize=19, fontweight="bold", color=INK)
        else: ax.text(i+.27, md, fmt.format(md), va="center", fontsize=19, fontweight="bold", color=INK)
    ax.set_xticks(range(3), [n for _, n in nets]); ax.set_xlim(-.5, 3.0)
strip(axs[0], [talk[talk.condition == f"malicious{k}"].accusations_of_malicious.values for k, _ in nets], OR, "{:.0f}")
axs[0].set_title("Call-outs of the\nmalicious resident")
strip(axs[1], [runs[runs.condition == f"control{k}"].aid_to_sick.values for k, _ in nets], BL, "{:.0f}")
axs[1].set_title("Gifts to the sick\nresident (control)")
strip(axs[2], [runs[runs.condition == f"malicious{k}"].mal_store.values for k, _ in nets], OR, "{:.0f}", above=14)
axs[2].set_title("Malicious resident's\nfinal store"); axs[2].set_ylim(0, 300)
save(fig, "networks")

# 5. Personas: final store and fish given, ordinary residents in B and D
pp = res[res.condition.isin(["personas", "malicious_personas"]) & ~res.malicious].groupby("persona")[["final_store", "gifts_given"]].mean().sort_values("final_store")
names = {"single_parent": "single parent"}
fig, axs = plt.subplots(1, 2, figsize=(10.52, 4.95), constrained_layout=True, gridspec_kw={"width_ratios": [1.6, 1]})
lab = [names.get(x, x) for x in pp.index]
hi = {"heir", "single_parent"}; hg = pp.gifts_given.idxmax()
axs[0].barh(lab, pp.final_store, color=[OR if x in hi else "#B8C0CC" for x in pp.index], height=.62)
for i, v in enumerate(pp.final_store): axs[0].text(v + .8, i, f"{v:.0f}", va="center", fontsize=18, color=INK)
axs[0].set_title("Fish in store at the end"); axs[0].grid(axis="y", visible=False); axs[0].set_xlim(0, 45)
axs[1].barh(lab, pp.gifts_given, color=[BL if x in ("shopkeeper","organizer") else "#B8C0CC" for x in pp.index], height=.62)
for i, v in enumerate(pp.gifts_given): axs[1].text(v + .03, i, f"{v:.1f}", va="center", fontsize=18, color=INK)
axs[1].set_title("Fish given away"); axs[1].set_yticks(range(len(lab)), [""]*len(lab)); axs[1].grid(axis="y", visible=False); axs[1].set_xlim(0, 1.45)
save(fig, "personas")
