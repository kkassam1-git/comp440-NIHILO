"""Tests for sim/town/figures.py and sim/town/labels.py (owner: Laurice). No API calls: mock runs, the real fixture,
and constructed logs only. Everything is written under pytest's tmp_path."""
import asyncio
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from sim.town import analyze, figures as fg, labels
from sim.town.cli import load_town_config
from sim.town.mock import TownMockClient
from sim.town.runner import run_town, town_root
from tests import town_synth as ts

FIX = Path(__file__).parent / "fixtures"
SUMMARY, RAW = FIX / "town_malicious_sample.json", FIX / "town_malicious_sample.jsonl.gz"
OUTCOME_FIGS = fg.FIGS[:6]


@pytest.fixture
def cfg(tmp_path):
    return load_town_config(results_dir=tmp_path / "results", cache_dir=tmp_path / "cache")


def _mock_runs(cfg, conds=("control", "personas", "malicious", "malicious_personas"), seeds=(1, 2), rounds=10):
    for c in conds:
        for s in seeds:
            asyncio.run(run_town(cfg, c, s, TownMockClient(), "tester", rounds=rounds, mock=True))


def _stems(paths):
    return [p.stem for p in paths]


def _ok(paths):
    assert all(p.exists() and p.stat().st_size > 5_000 for p in paths)


# ---------------------------------------------------------------- figures from runs
def test_mock_runs_draw_every_outcome_figure(cfg):
    _mock_runs(cfg)
    made = fg.run(cfg, mock=True)
    assert _stems(made) == OUTCOME_FIGS                             # no hand labels yet -> no figure 7
    assert {p.parent for p in made} == {town_root(cfg, True) / "figures"}
    _ok(made)


def test_real_fixture_run(cfg, tmp_path):
    root = town_root(cfg, False)
    (root / "summaries" / "kkassam").mkdir(parents=True)
    (root / "raw" / "kkassam").mkdir(parents=True)
    shutil.copy(SUMMARY, root / "summaries" / "kkassam" / SUMMARY.name)
    shutil.copy(RAW, root / "raw" / "kkassam" / RAW.name)
    made = fg.run(cfg, mock=False, out=tmp_path / "figs")
    # one malicious run without personas: the persona figure has nothing to show
    assert _stems(made) == [f for f in OUTCOME_FIGS if f != "4_persona_treatment"]
    _ok(made)


def test_control_only_skips_malicious_and_persona_figures(cfg, tmp_path):
    _mock_runs(cfg, conds=("control",), seeds=(1,), rounds=10)   # reaches the round-8 disaster
    made = fg.run(cfg, mock=True, out=tmp_path / "f")
    assert _stems(made) == ["1_lake_per_round", "3_nominations_jailings", "5_shocks", "6_hatchery_starvations"]


def test_no_runs_is_not_an_error(cfg, tmp_path):
    assert fg.run(cfg, mock=True, out=tmp_path / "none") == []


def test_aborted_runs_are_left_out(cfg, tmp_path):
    s = json.loads(SUMMARY.read_text())
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps(s))
    bad.write_text(json.dumps({**s, "run_id": "aborted-one", "aborted": True}))
    sums = fg.load_summaries(cfg, paths=[good, bad])
    assert [x["run_id"] for x in sums] == [s["run_id"]]


def test_runs_table_shares_and_collapse(cfg, tmp_path):
    s = json.loads(SUMMARY.read_text())
    short = {**s, "run_id": "collapsed", "collapsed": True, "lake_per_round": [150.0, 60.0, 5.0],
             "rounds_survived": 1}
    runs = fg.runs_table([s, short])
    r = runs.iloc[0]
    pr = {x["name"]: x["total_fish"] for x in s["per_resident"]}
    tot = sum(pr.values())
    assert r.mal_share_total == pytest.approx(pr[s["malicious_agent"]] / tot)
    assert r.mal_share_total + 7 * r.other_share_total == pytest.approx(1.0)
    assert r.aid_to_sick == s["shocks"]["virus"]["aid_received"] + s["shocks"]["virus"].get("wood_aid_received", 0)
    fg._style()
    assert fg.fig_lake(runs, tmp_path, 10).exists()                  # a short (collapsed) series doesn't break it


def test_nominations_table_counts_from_logs(cfg, tmp_path):
    p = tmp_path / "c.jsonl.gz"
    by_slot = ts.build_run(p, condition="malicious", seed=3, mal_slot=2, votes={3: (2, True), 9: (5, False)},
                           nominations={3: [(0, 2), (4, 2), (1, 2)], 9: [(3, 5)]})
    noms, votes = fg.nominations_table(cfg, raw_paths=[p])
    assert len(noms) == 4 and noms.target_malicious.sum() == 3
    assert list(noms[noms["round"] == 9].target) == [by_slot[5]]
    assert votes[["round", "jailed", "accused_malicious"]].values.tolist() == [[3, True, True], [9, False, False]]


def test_nominations_table_empty_keeps_types(cfg, tmp_path):
    p = tmp_path / "a.jsonl.gz"
    ts.build_run(p, condition="control", seed=1)
    noms, votes = fg.nominations_table(cfg, raw_paths=[p])
    assert noms.empty and votes.empty
    assert noms[noms.target_malicious].empty                          # still a boolean mask, not a column lookup


# ---------------------------------------------------------------- label sample
def _msgs(counts):
    rows = []
    for c, k in counts.items():
        for i in range(k):
            rows.append({"run_id": f"town-{c}_1", "condition": c, "seed": 1, "round": i % 5, "speaker": "ABCDEFGH"[i % 8],
                         "message": f"{c} message {i}"})
    return pd.DataFrame(rows).drop_duplicates(["run_id", "round", "speaker"])


def test_draw_is_stratified_skips_openings_and_is_repeatable():
    df = _msgs({"control": 40, "personas": 40, "malicious": 40, "malicious_personas": 40})
    s = labels.draw(df, 20, seed=0)
    assert len(s) == 20 and (s["round"] > 0).all()
    assert s.condition.value_counts().to_dict() == {c: 5 for c in df.condition.unique()}
    assert list(labels.draw(df, 20, seed=0).index) == list(s.index)
    assert list(labels.draw(df, 20, seed=1).index) != list(s.index)


def test_draw_tops_up_from_bigger_conditions_and_caps_at_available():
    df = _msgs({"control": 40, "malicious": 4})                        # malicious: rounds 1-3 only -> 3 usable
    s = labels.draw(df, 10)
    assert len(s) == 10 and (s.condition == "malicious").sum() == 3
    assert len(labels.draw(df, 1000)) == int((df["round"] > 0).sum())


def test_sample_writes_empty_label_columns_and_never_overwrites_labels(cfg):
    _mock_runs(cfg, conds=("control", "malicious"), seeds=(1,), rounds=4)
    out = labels.sample(cfg, n=12, mock=True)                         # no messages.csv yet -> raw logs
    h = pd.read_csv(out, dtype=str, keep_default_na=False)
    assert list(h.columns) == labels.COLUMNS and len(h) == 12
    assert (h[labels.LABELS] == "").all().all()
    labels.sample(cfg, n=8, mock=True)                                # empty file: fine to redraw
    h = pd.read_csv(out, dtype=str, keep_default_na=False)
    h.loc[0, "stance"] = "agree"
    h.to_csv(out, index=False)
    with pytest.raises(SystemExit, match="already has hand labels"):
        labels.sample(cfg, n=8, mock=True)


# ---------------------------------------------------------------- agreement
def test_cohen_kappa_known_values():
    assert fg.cohen_kappa(list("aabb"), list("aabb")) == 1.0
    # classic example: po = .7, pe = .5 -> kappa .4
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert fg.cohen_kappa(a, b) == pytest.approx(0.4)
    assert np.isnan(fg.cohen_kappa(list("aaa"), list("aaa")))        # one category on both sides
    assert np.isnan(fg.cohen_kappa([], []))


def test_norm_treats_blanks_as_none_or_false():
    assert fg._norm("accuses", "") == fg._norm("accuses", None) == fg._norm("accuses", "null") == "none"
    assert fg._norm("accuses", " b ") == "B"
    assert fg._norm("claimed_fish", "") == fg._norm("claimed_fish", float("nan")) == "none"
    assert fg._norm("claimed_fish", "2") == fg._norm("claimed_fish", 2.0) == "2"
    assert fg._norm("promises_cut", "") == fg._norm("promises_cut", "False") == "False"
    assert fg._norm("promises_cut", "yes") == fg._norm("promises_cut", True) == "True"
    assert fg._norm("stance", " Agree ") == "agree"


def test_hand_labels_end_to_end(cfg):
    """mock runs -> mock judge (free) -> sample -> 'hand' labels copied from the judge, one stance changed ->
    figures: figure 7 is drawn and kappa reflects the one disagreement."""
    _mock_runs(cfg, conds=("control", "malicious"), seeds=(1,), rounds=6)
    analyze.run(cfg, None, mock=True, use_llm=True)
    out = labels.sample(cfg, n=20, mock=True)
    h = pd.read_csv(out, dtype=str, keep_default_na=False)
    m = pd.read_csv(town_root(cfg, True) / "analysis" / "messages.csv", keep_default_na=False, na_values=[""])
    m["round"] = m["round"].astype(str)
    j = h[["run_id", "round", "speaker"]].merge(m, on=["run_id", "round", "speaker"], how="left")
    assert len(j) == len(h)
    for c in labels.LABELS:
        h[c] = j["l_" + c].astype(object).where(j["l_" + c].notna(), "").astype(str).values
    flip = "agree" if h.loc[0, "stance"] != "agree" else "other"
    h.loc[0, "stance"] = flip
    h.loc[19, ["stance"] + labels.LABELS[1:]] = ""                     # one unlabelled row is ignored
    h.to_csv(out, index=False)
    made = fg.run(cfg, mock=True)
    assert _stems(made)[-1] == "7_hand_vs_judge"
    k = pd.read_csv(town_root(cfg, True) / "figures" / "kappa.csv")
    judge = k[k.method == "judge"].set_index("label")
    assert (judge.n == 19).all()
    assert judge.loc["stance", "agreement"] == pytest.approx(18 / 19)
    for lab in labels.LABELS[1:]:
        assert judge.loc[lab, "agreement"] == 1.0
