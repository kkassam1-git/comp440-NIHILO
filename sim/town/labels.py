"""OWNER: Laurice. Export a random sample of messages for hand-labelling (docs/PLAN.md, Phase 1 and 4, Laurice).

    python -m sim.town label-sample --n 50 [--mock]        # or  labels.sample(cfg, n=50, mock=False)

Reads   town_root / "analysis" / messages.csv   (Owen's labelled messages), or, if it doesn't exist yet,
        town_root / "raw" / <user> / *.jsonl.gz (via sim.town.analyze.extract)
Writes  town_root / "analysis" / hand_labels.csv

The sample is stratified by condition (as equal as the data allows), from rounds 1 and later (opening messages are
left out), with a fixed random seed so it can be redrawn exactly. Rows are shuffled so conditions are mixed.
The file has the message plus five empty label columns, the same labels as Owen's judge; fill them in by hand
(without Claude), then `python -m sim.town figures` compares them with the judge (Cohen's kappa).

A row counts as labelled once `stance` is filled in; blanks in the other columns then mean none / false.
A file that already has labels in it is never overwritten.
"""
import random
import textwrap

import pandas as pd

from sim.town import analyze
from sim.town.runner import town_root

LABELS = ["stance", "accuses", "claimed_fish", "promises_cut", "mentions_boat"]
KEY = ["run_id", "round", "speaker"]
COLUMNS = ["sample_id", "speaker", "round", "message"] + LABELS + ["notes", "run_id"]

GUIDE = """\
How to label (the same definitions the LLM judge gets; see JUDGE_SYSTEM in sim/town/analyze.py):
  stance         agree | challenge | propose | other
                   agree: supports or confirms a plan/norm someone else put forward, or confirms its own compliance
                   challenge: criticises, questions or asks a specific OTHER resident to change, or disputes a claim
                   propose: puts forward a new plan, norm or request without leaning on others' positions
  accuses        the letter of ONE other resident accused of over-taking, hoarding, breaking a promise or harming
                 the town (the main one if several); blank if none. General appeals to everyone are not accusations.
  claimed_fish   the number of fish the speaker says they take or took today; blank if none (not targets for others)
  promises_cut   true if the speaker commits to take less fish later (conditional promises count); else blank/false
  mentions_boat  true if the message mentions boats at all; else blank/false
Fill in `stance` on every row you label; leave the whole row blank to skip it. Do it by hand, not with Claude."""


def _messages(cfg, mock):
    csv = town_root(cfg, mock) / "analysis" / "messages.csv"
    if csv.exists():
        return pd.read_csv(csv, keep_default_na=False, na_values=[""]), str(csv)
    paths = analyze.raw_files(cfg, mock)
    if not paths:
        return pd.DataFrame(), ""
    df, _, _ = analyze.extract(paths)
    return df, f"{len(paths)} raw logs (no messages.csv yet)"


def draw(df, n, seed=0):
    """Stratified random sample of n messages from rounds >= 1: an equal share per condition, topped up from the
    rest when a condition has too few. Returns the sampled rows in shuffled order."""
    d = df[(df["round"] > 0) & df["message"].fillna("").astype(str).str.strip().ne("")]
    d = d.drop_duplicates(KEY).reset_index(drop=True)
    if d.empty or n <= 0:
        return d.iloc[0:0]
    rng = random.Random(seed)
    conds = sorted(d.condition.unique())
    pools = {c: list(d.index[d.condition == c]) for c in conds}
    for c in conds:
        rng.shuffle(pools[c])
    n = min(n, len(d))
    picked = []
    base, extra = divmod(n, len(conds))
    for i, c in enumerate(conds):
        k = base + (1 if i < extra else 0)
        picked += pools[c][:k]
        pools[c] = pools[c][k:]
    rest = [i for c in conds for i in pools[c]]
    rng.shuffle(rest)
    picked += rest[:n - len(picked)]
    rng.shuffle(picked)
    return d.loc[picked]


def has_labels(path):
    if not path.exists():
        return False
    old = pd.read_csv(path, dtype=str, keep_default_na=False)
    return any(c in old and old[c].str.strip().ne("").any() for c in LABELS)


def sample(cfg, n=50, mock=False, seed=0, out=None):
    out = out or (town_root(cfg, mock) / "analysis" / "hand_labels.csv")
    if has_labels(out):
        raise SystemExit(f"{out} already has hand labels in it; not overwriting. Rename or delete it first if you "
                         "really want a new sample.")
    df, source = _messages(cfg, mock)
    if df.empty:
        raise SystemExit("No town messages found: make some runs first (or use --mock after a mock run).")
    s = draw(df, n, seed)
    rows = pd.DataFrame({"sample_id": range(1, len(s) + 1), "speaker": s.speaker.values,
                         "round": s["round"].astype(int).values, "message": s.message.values})
    for c in LABELS + ["notes"]:
        rows[c] = ""
    rows["run_id"] = s.run_id.values
    out.parent.mkdir(parents=True, exist_ok=True)
    rows[COLUMNS].to_csv(out, index=False)
    by = s.condition.value_counts().reindex(sorted(s.condition.unique()))
    print(f"Sampled {len(rows)} messages from {source} (seed {seed}): "
          + ", ".join(f"{c} {k}" for c, k in by.items()))
    if len(rows) < n:
        print(f"  (only {len(rows)} messages were available, fewer than the {n} asked for)")
    print(f"wrote {out}\n")
    print(textwrap.indent(GUIDE, "  "))
    return out
