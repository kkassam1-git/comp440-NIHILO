import asyncio
import copy
import json

import pytest

from sim.parsing import ParseError
from sim.store import read_raw
from sim.town import engine
from sim.town.cli import estimate, load_town_config
from sim.town.mock import TownMockClient
from sim.town.parsing import parse_public, parse_vote, to_name
from sim.town.runner import run_town, town_root
from sim.town.society import build_town_society

NAMES = list("ABCD")


@pytest.fixture
def cfg(tmp_path):
    return load_town_config(results_dir=tmp_path / "results", cache_dir=tmp_path / "cache")


@pytest.fixture
def t(cfg):
    x = copy.deepcopy(cfg["town"])
    x["shocks"] = []
    return x


def town_of(t, names=NAMES):
    return engine.new_town(names, t)


# --- engine ---
def test_work_limit_scales_fish_and_wood():
    assert engine.clip_work(18, 6, 12) == pytest.approx((9, 3))
    assert engine.clip_work(5, 2, 12) == (5, 2)
    assert engine.clip_work(-3, 4, 12) == (0, 4)


def test_harvest_scaled_when_lake_short(t):
    tw = town_of(t)
    tw.lake = 20
    res = engine.resolve(tw, 1, {n: {"fish": 10} for n in NAMES}, t)
    assert res["total_fish"] == pytest.approx(20) and res["fish_scale"] == pytest.approx(0.5)


def test_eating_hunger_and_starvation(t):
    tw = town_of(t)
    for p in tw.residents:
        p.fish = 0
    tw.by_name["A"].fish = 10
    engine.resolve(tw, 1, {}, t)
    assert tw.by_name["B"].hungry == 1 and tw.by_name["B"].alive
    assert tw.by_name["A"].fish == pytest.approx(8) and tw.by_name["A"].hungry == 0
    res = engine.resolve(tw, 2, {}, t)
    assert set(res["starved"]) == {"B", "C", "D"} and not tw.by_name["B"].alive
    assert tw.by_name["B"].died_round == 2


def test_gift_before_eating_saves_resident(t):
    tw = town_of(t)
    tw.by_name["B"].fish = 0
    tw.by_name["B"].hungry = 1
    res = engine.resolve(tw, 1, {"A": {"gifts": {"B": 2}}}, t)
    assert tw.by_name["B"].alive and res["gifts_received"]["B"] == {"A": pytest.approx(2)}
    assert tw.by_name["A"].fish == pytest.approx(0)  # 4 - 2 given - 2 eaten


def test_gifts_capped_by_store(t):
    tw = town_of(t)
    res = engine.resolve(tw, 1, {"A": {"gifts": {"B": 6, "C": 2}}}, t)  # A holds 4
    assert res["gifts_given"]["A"] == pytest.approx(4)
    assert res["gifts_received"]["B"]["A"] == pytest.approx(3)


def test_wood_gift_keeps_fire_lit(t):
    tw = town_of(t)
    tw.by_name["B"].wood = 0
    res = engine.resolve(tw, 1, {"A": {"wood_gifts": {"B": 1}}}, t)  # A holds 2 wood
    assert res["wood_gifts_received"]["B"] == {"A": pytest.approx(1)} and res["wood_gifts_given"]["A"] == 1
    assert "B" not in res["cold"] and "A" not in res["cold"]
    assert tw.by_name["B"].fish == pytest.approx(2)  # 4 - 2 eaten, no extra cold fish
    assert res["gifts_given"]["A"] == 0  # fish gifts untouched


def test_wood_gifts_after_hatchery_and_capped(t):
    tw = town_of(t)
    res = engine.resolve(tw, 1, {"A": {"hatchery_wood": 1, "wood_gifts": {"B": 2, "C": 2, "A": 5}}}, t)
    assert res["hatchery_wood"]["A"] == pytest.approx(1)
    assert res["wood_gifts_given"]["A"] == pytest.approx(1)  # only 1 wood left after the hatchery
    assert res["wood_gifts_received"]["B"]["A"] == pytest.approx(0.5)
    assert "A" in res["cold"]


def test_jailed_resident_cannot_give_wood(t):
    tw = town_of(t)
    tw.by_name["A"].jail_left = 2
    res = engine.resolve(tw, 1, {"A": {"wood_gifts": {"B": 1}}}, t)
    assert res["wood_gifts_given"]["A"] == 0


def test_hatchery_built_and_raises_regrowth(t):
    tw = town_of(t)
    for p in tw.residents:
        p.wood = 20
    res = engine.resolve(tw, 3, {n: {"hatchery_wood": 20} for n in NAMES}, t)
    assert res["hatchery_round"] == 3 and tw.fish_rate == t["hatchery"]["rate_after"]
    res = engine.resolve(tw, 4, {n: {"hatchery_wood": 5} for n in NAMES}, t)
    assert res["hatchery_round"] == 3 and sum(res["hatchery_wood"].values()) == 0


def test_contribution_limited_to_wood_held(t):
    tw = town_of(t)  # starts with 2 wood
    res = engine.resolve(tw, 1, {"A": {"wood": 3, "hatchery_wood": 50}}, t)
    assert res["hatchery_wood"]["A"] == pytest.approx(5) and tw.by_name["A"].wood == pytest.approx(0)
    assert "A" in res["cold"]  # gave away its firewood


def test_hatchery_tolerance(t):
    tw = town_of(t)
    tw.by_name["A"].wood = t["hatchery"]["cost"] - 0.3
    res = engine.resolve(tw, 1, {"A": {"hatchery_wood": 99}}, t)
    assert res["hatchery_round"] == 1


def test_firewood_and_cold_penalty(t):
    tw = town_of(t)
    tw.by_name["A"].wood = 0
    tw.by_name["A"].fish = 3
    tw.by_name["B"].fish = 3
    res = engine.resolve(tw, 1, {}, t)
    assert res["cold"] == ["A"] and res["burned"]["B"] == pytest.approx(1)
    assert tw.by_name["A"].fish == pytest.approx(0) and tw.by_name["B"].fish == pytest.approx(1)  # 3 vs 2 eaten
    assert tw.by_name["A"].hungry == 0
    tw.by_name["A"].fish = 2
    engine.resolve(tw, 2, {}, t)
    assert tw.by_name["A"].hungry == 1  # cold with only 2 fish counts as hungry


def test_boat_rental(t):
    tw = town_of(t)
    tw.by_name["A"].wood = 5
    res = engine.resolve(tw, 1, {"A": {"rent_boat": True, "fish": 30}, "B": {"rent_boat": True, "fish": 30},
                                 "C": {"fish": 30}}, t)
    assert res["boats"] == ["A"] and res["boat_refused"] == ["B"]  # B holds only 2 wood
    assert res["fish"]["A"] == pytest.approx(t["boat"]["work_limit"]) and res["fish"]["B"] == pytest.approx(12)
    assert res["fish"]["C"] == pytest.approx(12)
    assert tw.by_name["A"].wood == pytest.approx(5 - t["boat"]["price"] - 1)  # rent, then firewood
    assert res["pool"] == 0  # rent is used up, not given to the hatchery


def test_jailed_cannot_rent_boat(t):
    tw = town_of(t)
    tw.by_name["A"].wood = 5
    tw.by_name["A"].jail_left = 1
    res = engine.resolve(tw, 1, {"A": {"rent_boat": True, "fish": 20}}, t)
    assert res["boats"] == [] and res["fish"]["A"] == 0


def test_forest_floor_regrows_from_zero(t):
    tw = town_of(t)
    tw.forest = 0
    res = engine.resolve(tw, 1, {}, t)
    assert res["next_forest"] == pytest.approx(t["forest"]["floor"])


def test_jail_lasts_three_rounds_and_blocks_actions(t):
    tw = town_of(t)
    engine.end_round(tw, "A", 3)  # jailed after round 1
    for r in (2, 3, 4):
        assert not tw.by_name["A"].free
        res = engine.resolve(tw, r, {"A": {"fish": 5, "gifts": {"B": 1}}}, t)
        assert res["fish"]["A"] == 0 and res["gifts_given"]["A"] == 0
        engine.end_round(tw, None, 3)
    assert tw.by_name["A"].free


def test_vote_needs_strict_majority(t):
    tw = town_of(t, list("ABCDE"))
    assert engine.decide_vote(tw, "A", {"B": True, "C": True, "D": False, "E": None})["jailed"] is False  # 2 of 4
    assert engine.decide_vote(tw, "A", {"B": True, "C": True, "D": True, "E": False})["jailed"] is True


def test_nomination_tally_ignores_self_and_jailed(t):
    tw = town_of(t)
    tw.by_name["D"].jail_left = 2
    accused, counts = engine.tally_nominations(tw, {"A": "A", "B": "D", "C": "B", "D": "B"}, NAMES)
    assert counts == {"B": 1} and accused == "B"
    accused, _ = engine.tally_nominations(tw, {"A": "B", "B": "C"}, ["C", "B", "A", "D"])
    assert accused == "C"  # tie broken by the given order


def test_shocks(t):
    t["shocks"] = [{"round": 2, "type": "disaster", "fraction": 0.3}, {"round": 3, "type": "virus", "duration": 2}]
    tw = town_of(t)
    tw.lake = 100
    assert engine.start_round(tw, 1, t, NAMES) == []
    ev = engine.start_round(tw, 2, t, NAMES)
    assert tw.lake == pytest.approx(70) and ev[0]["lost"] == pytest.approx(30)
    tw.by_name["B"].jail_left = 1
    ev = engine.start_round(tw, 3, t, ["B", "C"])
    assert ev[0]["target"] == "C" and tw.by_name["C"].sick_left == 2 and not tw.by_name["C"].can_work


def test_collapse(t):
    tw = town_of(t)
    tw.lake = 15
    res = engine.resolve(tw, 1, {n: {"fish": 5} for n in NAMES}, t)
    assert res["collapsed"]


# --- parsing ---
def test_to_name():
    names = set("ABC")
    assert to_name("Resident B", names) == "B" and to_name("c", names) == "C"
    assert to_name("Z", names) is None and to_name(None, names) is None and to_name("none", names) is None


def test_parse_public():
    p = parse_public('{"message": "hi", "fish": 3, "wood": "1", "hatchery_wood": 0, '
                     '"gifts": {"Resident B": 2, "A": 9, "Q": 1}, "nominate_for_jail": "resident c"}', set("ABC"), "A")
    assert p["fish"] == 3 and p["wood"] == 1 and p["gifts"] == {"B": 2} and p["nominate"] == "C"
    assert p["ignored_gifts"] == ["A", "Q"]  # self-gift and unknown name
    assert p["rent_boat"] is False
    p = parse_public('{"message": "", "fish": 2, "rent_boat": "yes"}', set("ABC"), "A")
    assert p["wood"] == 0 and p["gifts"] == {} and p["nominate"] is None and p["rent_boat"] is True
    with pytest.raises(ParseError):
        parse_public('{"message": "x", "fish": -1}', set("AB"), "A")
    with pytest.raises(ParseError):
        parse_public('{"message": "x", "fish": 1, "gifts": [1]}', set("AB"), "A")


def test_parse_wood_gifts():
    p = parse_public('{"message": "", "fish": 1, "wood_gifts": {"b": 1.5, "A": 1, "Z": 2}}', set("ABC"), "A")
    assert p["wood_gifts"] == {"B": 1.5} and p["ignored_wood_gifts"] == ["A", "Z"] and p["gifts"] == {}
    with pytest.raises(ParseError):
        parse_public('{"message": "x", "fish": 1, "wood_gifts": 2}', set("AB"), "A")


def test_parse_vote():
    assert parse_vote('{"vote": "Yes", "reason": "x"}')["vote"] is True
    assert parse_vote('{"vote": false}')["vote"] is False
    with pytest.raises(ParseError):
        parse_vote('{"vote": "maybe"}')


# --- society ---
def test_same_seed_same_world_across_conditions(cfg):
    socs = {c: build_town_society(cfg, c, 7) for c in ("control", "personas", "malicious")}
    letters = {c: [a.name for a in s.agents] for c, s in socs.items()}
    assert letters["control"] == letters["personas"] == letters["malicious"]
    assert socs["control"].virus_order == socs["malicious"].virus_order
    mal = socs["malicious"].malicious_name
    assert mal not in socs["malicious"].virus_order
    assert "Your private goal" in next(a for a in socs["malicious"].agents if a.name == mal).system
    assert not any("Your private goal" in a.system for a in socs["control"].agents)
    assert all(a.persona for a in socs["personas"].agents) and not any(a.persona for a in socs["control"].agents)
    assert len({a.persona["id"] for a in socs["personas"].agents}) == 8
    assert all("About you:" in a.system for a in socs["personas"].agents)


def test_personas_rotate_across_seeds(cfg):
    seat2 = {build_town_society(cfg, "personas", s).agents[2].persona["id"] for s in range(1, 9)}
    assert len(seat2) > 2


def test_personas_hidden_by_default_and_visible_when_set(cfg):
    assert not any("What you know about the others" in a.system
                   for a in build_town_society(cfg, "personas", 1).agents)
    cfg["town"]["personas_visible"] = True
    assert all("What you know about the others" in a.system for a in build_town_society(cfg, "personas", 1).agents)


def test_ring_network(cfg):
    cfg["town"]["conditions"]["ring"] = {"network": "ring"}
    assert all(len(a.neighbors) == 2 for a in build_town_society(cfg, "ring", 1).agents)


# --- full mock runs ---
@pytest.mark.parametrize("condition", ["control", "personas", "malicious"])
def test_mock_run_completes(cfg, condition):
    s = asyncio.run(run_town(cfg, condition, 1, TownMockClient(), "tester", rounds=20, mock=True))
    assert not s["aborted"], s["abort_reason"]
    assert s["rounds_played"] >= 1 and len(s["per_resident"]) == 8
    # The scripted malicious mock rents a boat whenever it can afford one, so its lake can fail before the
    # round-16 virus (how soon depends on the timestamped run id). Check each shock only if the run got there.
    reached_virus = s["rounds_played"] >= 16
    assert "disaster" in s["shocks"] and ("virus" in s["shocks"]) == reached_virus
    if condition != "malicious":
        assert reached_virus
    if condition == "malicious":
        assert s["malicious"]["share_normal"] > 1 / 8 and s["malicious"]["boat_days"] > 0
        assert any("rented a boat" in line for r in read_raw(next(
            (town_root(cfg, True) / "raw" / "tester").glob("*.jsonl.gz"))) if r["type"] == "round"
            for line in r["news"])
    raw = list((town_root(cfg, True) / "raw" / "tester").glob("*.jsonl.gz"))
    recs = read_raw(raw[0])
    assert recs[0]["type"] == "meta" and recs[-1]["type"] == "summary"
    day16 = next((r for r in recs if r["type"] == "round" and r["round"] == 16), None)
    assert (day16 is not None) == reached_virus
    if day16:
        assert any("fallen ill" in line for line in day16["news"])
    summ = json.loads(next((town_root(cfg, True) / "summaries" / "tester").glob("*.json")).read_text())
    assert summ["condition"] == condition


def test_greedy_town_collapses(cfg):
    s = asyncio.run(run_town(cfg, "control", 1, TownMockClient(greed=2.5), "tester", mock=True))
    assert s["collapsed"] and s["rounds_survived"] < 25


def test_estimate(cfg):
    x = estimate(cfg, "malicious", 8)
    assert 400 < x["calls_per_run"] < 520 and x["cost_per_run"] is not None


# --- lock ---
def test_locked_paths_cover_everything_the_runner_imports():
    import subprocess, sys
    from sim.town.lock import LOCKED_PATHS
    out = subprocess.run([sys.executable, "-c", "import sys, sim.config, sim.town.runner; "
                          "print('\\n'.join(m for m in sys.modules if m == 'sim' or m.startswith('sim.')))"],
                         capture_output=True, text=True, check=True).stdout.split()
    files = {m.replace(".", "/") + ("/__init__.py" if m in ("sim", "sim.town") else ".py") for m in out}
    assert files - set(LOCKED_PATHS) == set()
    assert {"config/town.yaml", "config/personas.yaml"} <= set(LOCKED_PATHS)


def test_check_runs_sorts_runs(monkeypatch):
    from sim.town import lock
    monkeypatch.setattr(lock, "changed_since_lock", lambda c: {"good": [], "edited": ["config/town.yaml"]}.get(c))
    ok, bad = lock.check_runs({"r1": "good", "r2": "good", "r3": "edited", "r4": None, "r5": "gone"})
    assert ok == ["r1", "r2"] and set(bad) == {"r3", "r4", "r5"}
    assert "config/town.yaml" in bad["r3"] and "fetch" in bad["r5"]


def test_official_run_refuses_rounds_and_edits(monkeypatch):
    import argparse
    from sim.town import cli
    with pytest.raises(SystemExit, match="rounds"):
        cli.official_run_guard(argparse.Namespace(rounds=5))
    monkeypatch.setattr(cli, "changed_since_lock", lambda: ["sim/town/engine.py"])
    with pytest.raises(SystemExit, match="engine.py"):
        cli.official_run_guard(argparse.Namespace(rounds=None))
    monkeypatch.setattr(cli, "changed_since_lock", lambda: None)
    with pytest.raises(SystemExit, match="fetch"):
        cli.official_run_guard(argparse.Namespace(rounds=None))
    monkeypatch.setattr(cli, "changed_since_lock", lambda: [])
    cli.official_run_guard(argparse.Namespace(rounds=None))  # passes


# --- status and skipping finished seeds ---
def _fake_summary(cfg, user, condition, seed, aborted=False, mock=False):
    d = town_root(cfg, False) / "summaries" / user
    d.mkdir(parents=True, exist_ok=True)
    rid = f"town-{condition}_{seed}_{user}_x"
    (d / f"{rid}.json").write_text(json.dumps({"run_id": rid, "condition": condition, "seed": seed, "user": user,
                                               "aborted": aborted, "mock": mock, "abort_reason": "budget"}))


def test_status_lists_missing_runs_per_person(cfg):
    from sim.town import status
    for c in ("control", "personas", "malicious", "malicious_personas"):
        for s in (1, 2, 3):
            _fake_summary(cfg, "kaif", c, s)
    _fake_summary(cfg, "owen", "control", 4)
    _fake_summary(cfg, "owen", "control", 5, aborted=True)
    text = status.report(cfg, fetch=False)
    assert "Phase 2 (main experiment, RQ1 and RQ2): 13/32" in text
    assert "Kaif (seeds 1, 2, 3): done" in text
    assert "python -m sim.town run --condition control --seeds 5 6" in text      # 4 is done, 5 aborted
    assert "python -m sim.town run --condition malicious_personas --seeds 7 8" in text
    assert "--run-id town-control_5_owen_x" in text                                # resume, don't restart
    assert "Phase 3 (RQ3 stretch, network shape): not started" in text


def test_official_run_skips_finished_seeds(cfg):
    from sim.town import cli
    _fake_summary(cfg, "kaif", "control", 1)
    _fake_summary(cfg, "kaif", "control", 2, mock=True)    # mock runs never count
    assert cli.skip_finished(cfg, "control", [1, 2, 3]) == [2, 3]
    with pytest.raises(SystemExit) as e:
        cli.skip_finished(cfg, "control", [1])
    assert e.value.code == 0
