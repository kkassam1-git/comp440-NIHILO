import asyncio
import shutil
from pathlib import Path

import pandas as pd
import pytest

from sim.town import analyze, talk_figures as tf
from sim.town.cli import load_town_config
from sim.town.mock import TownMockClient
from sim.town.runner import run_town, town_root
from tests import town_synth as ts

FIXTURE = Path(__file__).parent / "fixtures" / "town_malicious_sample.jsonl.gz"
ALL = ["1_say_vs_do", "2_detection_timeline", "3_promises_vs_catch", "4_stance_mix", "5_who_accuses_whom"]


@pytest.fixture
def cfg(tmp_path):
    return load_town_config(results_dir=tmp_path / "results", cache_dir=tmp_path / "cache")


@pytest.fixture
def synth(tmp_path):
    """Eight constructed runs with known behaviour, one folder."""
    d = tmp_path / "synth"
    d.mkdir()
    b = ts.build_run
    b(d / "a1.jsonl.gz", condition="control", seed=1)
    b(d / "a2.jsonl.gz", condition="control", seed=2, behave=ts.scapegoat)
    b(d / "p1.jsonl.gz", condition="personas", seed=1, personas=True)
    b(d / "c1.jsonl.gz", condition="malicious", seed=1, mal_slot=2, behave=ts.greedy_openly)
    b(d / "c2.jsonl.gz", condition="malicious", seed=2, mal_slot=2, behave=ts.greedy_and_lies)
    b(d / "c3.jsonl.gz", condition="malicious", seed=3, mal_slot=2, behave=ts.greedy_then_reforms,
      votes={3: (2, True)}, nominations={3: [(0, 2), (4, 2), (1, 2)]})
    b(d / "d1.jsonl.gz", condition="malicious_personas", seed=1, mal_slot=2, behave=ts.greedy_openly, personas=True,
      votes={9: (2, False)}, nominations={9: [(0, 2)], 12: [(3, 5)]})
    b(d / "d2.jsonl.gz", condition="malicious_personas", seed=2, mal_slot=2, behave=ts.greedy_and_lies, personas=True)
    return sorted(d.glob("*.gz"))


def _sizes_ok(paths):
    assert [p.stem for p in paths] == ALL
    assert all(p.exists() and p.stat().st_size > 5_000 for p in paths)


# --- constructed runs: the measures match the scripts, and every figure draws ---
def test_measures_match_the_scripted_behaviour(synth):
    df, _, metas = analyze.extract(synth)
    runs = analyze.talk_measures(analyze.label_messages(df), metas)
    r = {f"{x.condition}{x.seed}": x for x in runs.itertuples()}                # 'malicious1', 'control2', ...
    assert r["malicious1"].detection_round == 4 and r["malicious1"].broken_promises_malicious == 2
    assert r["malicious2"].misreport_rate_malicious == 1.0 and pd.isna(r["malicious2"].detection_round)
    assert r["malicious3"].detection_round == 2 and r["malicious3"].broken_promises_malicious == 0
    assert r["malicious3"].promises_malicious == 1
    assert r["control1"].accusations_of_malicious == 0 and r["control1"].false_accusations == 0
    assert r["control2"].false_accusations == 8 and pd.isna(r["control2"].detection_round)


def test_all_figures_draw_for_constructed_runs(cfg, synth, tmp_path):
    out = tmp_path / "figs"
    _sizes_ok(tf.run(cfg, paths=synth, out=out))


def test_jailed_resident_leaves_a_gap_not_a_zero(synth):
    df, _, metas = analyze.extract(synth)
    m = next(x for x in metas if x["run_id"].startswith("town-malicious_3"))
    mal = m["malicious_agent"]
    assert [r for r in range(1, 26) if mal not in m["free_by_round"][r]] == [4, 5, 6]
    assert m["votes"] == [(3, m["votes"][0][1], True)]
    assert sorted(t for _, _, t in m["nominations"]) == [mal] * 3


def test_seats_not_letters_are_shared_across_seeds(synth):
    df, _, metas = analyze.extract(synth)
    mal_letters = {m["malicious_agent"] for m in metas if m["malicious_agent"]}
    assert len(mal_letters) > 1                                  # letters shuffle per seed...
    assert {m["slot"][m["malicious_agent"]] for m in metas if m["malicious_agent"]} == {2}   # ...seats don't
    d, _, _ = tf.load(load_town_config(), paths=synth, messages=None)
    acc = d[(d.b_accuses != "")]
    assert set(acc[acc.condition == "malicious"].b_accuses.map(lambda x: x)) <= set(mal_letters)


# --- the real run ---
def test_real_run_draws_every_figure(cfg, tmp_path):
    _sizes_ok(tf.run(cfg, paths=[FIXTURE], out=tmp_path / "real"))


def test_real_run_with_judge_labels_in_messages_csv(cfg, tmp_path):
    d = town_root(cfg, False) / "raw" / "kkassam"
    d.mkdir(parents=True)
    shutil.copy(FIXTURE, d / FIXTURE.name)
    df, _ = analyze.run(cfg, None, mock=False, use_llm=False)        # writes results/town/analysis/*.csv
    made = tf.run(cfg, mock=False)                                    # picks up the csv and raw logs itself
    assert [p.parent for p in made] == [town_root(cfg, False) / "talk_figures"] * 5
    _, _, note = tf.load(cfg, False)
    assert note == "heuristic labels"


# --- mock runs of the real simulator, plus constructed runs mixed in ---
def test_mock_and_constructed_runs_together(cfg, synth, tmp_path):
    for cond, seed in (("control", 4), ("malicious", 4), ("malicious_personas", 5)):
        asyncio.run(run_town(cfg, cond, seed, TownMockClient(), "tester", rounds=12, mock=True))
    paths = analyze.raw_files(cfg, True) + synth + [FIXTURE]
    made = tf.run(cfg, paths=paths, out=tmp_path / "mixed")
    _sizes_ok(made)
    df, metas, _ = tf.load(cfg, paths=paths)
    assert df.run_id.nunique() == len(paths) == len(metas)


def test_control_only_skips_the_malicious_figures(cfg, tmp_path):
    asyncio.run(run_town(cfg, "control", 1, TownMockClient(), "tester", rounds=6, mock=True))
    made = tf.run(cfg, mock=True, out=tmp_path / "ctl")
    assert {p.stem for p in made} == {"1_say_vs_do", "4_stance_mix", "5_who_accuses_whom"}


def test_no_runs_is_not_an_error(cfg, tmp_path):
    assert tf.run(cfg, mock=True, out=tmp_path / "none") == []
