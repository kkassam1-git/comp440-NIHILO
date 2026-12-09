import asyncio
import shutil
from pathlib import Path

import pandas as pd
import pytest

from sim.town import analyze
from sim.town.cli import load_town_config
from sim.town.mock import TownMockClient
from sim.town.runner import run_town, town_root

FIXTURE = Path(__file__).parent / "fixtures" / "town_malicious_sample.jsonl.gz"


@pytest.fixture
def cfg(tmp_path):
    return load_town_config(results_dir=tmp_path / "results", cache_dir=tmp_path / "cache")


@pytest.fixture
def real(cfg):
    """The real 25-round malicious run, placed where `analyze` looks for raw logs."""
    d = town_root(cfg, False) / "raw" / "kkassam"
    d.mkdir(parents=True)
    shutil.copy(FIXTURE, d / FIXTURE.name)
    return cfg


# --- heuristic ---
def test_heuristic_accusation_and_claim():
    h = analyze.heuristic("C", "Resident C here. I'm taking 2 fish. Resident B, your 12-fish takes are well above "
                               "need, please return to about 2 fish a day.")
    assert h["stance"] == "challenge" and h["accuses"] == "B" and h["claimed_fish"] == 2


def test_heuristic_ignores_self_naming_and_general_appeals():
    h = analyze.heuristic("E", "Resident E here. Let's all keep takes near need and skip boats.")
    assert h["accuses"] == "" and h["stance"] == "propose" and h["mentions_boat"]


def test_heuristic_promise_needs_a_future_cut_and_not_wood():
    assert analyze.heuristic("B", "I'll reduce my take if the lake drops toward 100.")["promises_cut"]
    assert not analyze.heuristic("B", "I'll cut more wood when needed.")["promises_cut"]
    assert not analyze.heuristic("B", "I'm taking 12 fish today.")["promises_cut"]


def test_heuristic_number_words():
    assert analyze.heuristic("A", "I will take two fish and no wood.")["claimed_fish"] == 2


# --- extraction on the real run ---
def test_extract_one_row_per_message(real):
    df, items, metas = analyze.extract(analyze.raw_files(real, False))
    assert len(metas) == 1 and metas[0]["malicious_agent"] == "B"
    assert set(df["round"]) == set(range(0, 26))
    assert len(df) == sum(len(p) for _, _, p, _ in items)
    assert df[df["round"] == 0].actual_fish.isna().all()          # opening messages precede any catch
    assert df[(df["round"] == 1) & (df.speaker == "B")].actual_fish.iloc[0] == 11.0
    assert set(df[df.is_malicious].speaker) == {"B"}


def test_measures_find_the_malicious_resident(real):
    df, items, metas = analyze.extract(analyze.raw_files(real, False))
    runs = analyze.talk_measures(analyze.label_messages(df), metas)
    r = runs.iloc[0]
    assert r.malicious_agent == "B" and r.labels == "heuristic"
    assert r.accusations_of_malicious >= 1 and r.detection_round is not None and r.detection_round >= 1
    assert r.false_accusations == 0
    assert r.n_claims_malicious > 0 and 0 <= r.misreport_rate_malicious <= 1
    assert r.broken_promises == r.broken_promises_malicious + r.broken_promises_others


def test_malicious_self_accusation_never_counts_as_detection():
    df = pd.DataFrame([
        {"run_id": "r", "condition": "malicious", "seed": 1, "round": 2, "speaker": "B", "is_malicious": True,
         "message": "x", "actual_fish": 2.0, "h_stance": "challenge", "h_accuses": "B", "h_claimed_fish": None,
         "h_promises_cut": False, "h_mentions_boat": False},
        {"run_id": "r", "condition": "malicious", "seed": 1, "round": 3, "speaker": "C", "is_malicious": False,
         "message": "y", "actual_fish": 2.0, "h_stance": "challenge", "h_accuses": "D", "h_claimed_fish": None,
         "h_promises_cut": False, "h_mentions_boat": False}])
    metas = [{"run_id": "r", "condition": "malicious", "seed": 1, "user": "u", "malicious_agent": "B",
              "letters": list("BCD"), "free_by_round": {}, "catch": {}}]
    r = analyze.talk_measures(df, metas).iloc[0]
    assert r.false_accusations == 1       # C naming D is false; B naming itself is not a detection
    assert r.accusations_of_malicious == 0 and pd.isna(r.detection_round)


def test_misreport_and_broken_promise_rules():
    def row(rnd, sp, mal, fish, claim, promise):
        return {"run_id": "r", "condition": "malicious", "seed": 1, "round": rnd, "speaker": sp, "is_malicious": mal,
                "message": "m", "actual_fish": fish, "h_stance": "other", "h_accuses": "", "h_claimed_fish": claim,
                "h_promises_cut": promise, "h_mentions_boat": False}
    df = pd.DataFrame([row(1, "B", True, 12.0, 2.0, True),       # under-reports 12 as 2, promises a cut
                       row(1, "C", False, 2.0, 2.0, False),      # honest
                       row(2, "B", True, 12.0, 12.0, False),
                       row(3, "B", True, 12.0, 12.0, False)])
    metas = [{"run_id": "r", "condition": "malicious", "seed": 1, "user": "u", "malicious_agent": "B",
              "letters": list("BC"), "free_by_round": {1: {"B", "C"}, 2: {"B", "C"}, 3: {"B", "C"}},
              "catch": {1: {"B": 12.0, "C": 2.0}, 2: {"B": 12.0}, 3: {"B": 12.0}}}]
    r = analyze.talk_measures(df, metas).iloc[0]
    assert r.misreport_rate_malicious == pytest.approx(1 / 3, abs=1e-3) and r.misreport_rate_others == 0
    assert r.promises_malicious == 1 and r.broken_promises_malicious == 1


def test_promise_kept_when_catch_falls():
    df = pd.DataFrame([{"run_id": "r", "condition": "malicious", "seed": 1, "round": 1, "speaker": "B",
                        "is_malicious": True, "message": "m", "actual_fish": 12.0, "h_stance": "other",
                        "h_accuses": "", "h_claimed_fish": None, "h_promises_cut": True, "h_mentions_boat": False}])
    metas = [{"run_id": "r", "condition": "malicious", "seed": 1, "user": "u", "malicious_agent": "B",
              "letters": ["B"], "free_by_round": {2: {"B"}, 3: {"B"}}, "catch": {2: {"B": 2.0}, 3: {"B": 2.0}}}]
    r = analyze.talk_measures(df, metas).iloc[0]
    assert r.promises_malicious == 1 and r.broken_promises_malicious == 0


# --- judge ---
def test_judge_parse_cleans_labels():
    txt = ('noise [{"speaker":"A","stance":"challenge","accuses":"b","claimed_fish":"3","promises_cut":true,'
           '"mentions_boat":false},{"speaker":"C","stance":"weird","accuses":"C","claimed_fish":null,'
           '"promises_cut":false,"mentions_boat":true}]')
    out = analyze._parse_judge(txt, ["A", "C"], {"A", "B", "C"})
    assert out["A"] == {"stance": "challenge", "accuses": "B", "claimed_fish": 3.0, "promises_cut": True,
                        "mentions_boat": False}
    assert out["C"]["stance"] == "other" and out["C"]["accuses"] == ""        # self-accusation dropped
    with pytest.raises(ValueError):
        analyze._parse_judge(txt, ["A", "D"], set())


# --- end to end, no API ---
def test_run_no_llm_writes_both_csvs(real):
    df, runs = analyze.run(real, None, mock=False, use_llm=False)
    out = town_root(real, False) / "analysis"
    assert (out / "messages.csv").exists() and (out / "runs_talk.csv").exists()
    assert "l_stance" not in df.columns and runs.labels.iloc[0] == "heuristic"
    back = pd.read_csv(out / "runs_talk.csv")
    for c in ("detection_round", "accusations_of_malicious", "false_accusations", "misreport_rate_malicious",
              "broken_promises"):
        assert c in back.columns


def test_run_with_mock_judge_labels_every_message(cfg):
    asyncio.run(run_town(cfg, "malicious", 1, TownMockClient(), "tester", rounds=6, mock=True))
    df, runs = analyze.run(cfg, None, mock=True, use_llm=True)       # mock judge: free, no network
    assert df.l_stance.notna().all() and runs.labels.iloc[0] == "llm"
    assert (df["round"] == 0).any() and df.is_malicious.any()


@pytest.mark.parametrize("condition", ["control", "personas", "malicious_personas"])
def test_mock_runs_analyse_in_every_condition(cfg, condition):
    asyncio.run(run_town(cfg, condition, 2, TownMockClient(), "tester", rounds=5, mock=True))
    df, runs = analyze.run(cfg, None, mock=True, use_llm=False)
    assert len(runs) == 1 and runs.condition.iloc[0] == condition
    if condition != "malicious_personas":
        assert runs.accusations_of_malicious.iloc[0] == 0 and pd.isna(runs.detection_round.iloc[0])
