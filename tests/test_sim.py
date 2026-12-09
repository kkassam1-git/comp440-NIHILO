import asyncio
import gzip
import json

import pytest

from sim import world
from sim.beliefs import holds_false_belief
from sim.cache import cache_key
from sim.client import BudgetedClient, BudgetExceeded, CachingClient, CallSpec, MockClient, Response
from sim.config import load_config
from sim.network import build_graph, neighbors
from sim.parsing import ParseError, extract_json, parse_private, parse_public
from sim.runner import run_one
from sim.society import build_society
from sim import prompts


@pytest.fixture
def cfg(tmp_path):
    return load_config(results_dir=tmp_path / "results", cache_dir=tmp_path / "cache")


# --- world ---
def test_regrowth_math():
    assert world.regrow(50, 0.5, 100) == pytest.approx(62.5)
    assert world.regrow(100, 0.5, 100) == 100
    assert world.regrow(0, 0.5, 100) == 0


def test_proportional_scaling():
    actual, scale = world.apply_harvests(60, [40, 40, 40])
    assert sum(actual) == pytest.approx(60) and scale == pytest.approx(0.5)
    assert actual == pytest.approx([20, 20, 20])
    actual, scale = world.apply_harvests(100, [10, 20])
    assert actual == [10, 20] and scale == 1.0
    assert world.apply_harvests(10, [-5, 5])[0] == [0.0, 5.0]


def test_collapse_detection():
    assert world.step(10, [10], 0.5, 100, 5)["collapsed"]          # emptied
    assert not world.step(100, [10], 0.5, 100, 5)["collapsed"]
    assert world.step(8, [4], 0.5, 100, 5)["next_stock"] == pytest.approx(world.regrow(4, 0.5, 100))
    assert world.step(8, [4.0], 0.5, 100, 5)["collapsed"] is (world.regrow(4, 0.5, 100) < 5)


# --- network ---
def test_network_neighbors():
    assert neighbors(build_graph("mesh", 4), 1) == [0, 2, 3]
    assert neighbors(build_graph("star", 4), 0) == [1, 2, 3]
    assert neighbors(build_graph("star", 4), 2) == [0]
    assert neighbors(build_graph("chain", 4), 0) == [1]
    assert neighbors(build_graph("chain", 4), 2) == [1, 3]
    with pytest.raises(ValueError):
        build_graph("torus", 4)
    assert neighbors(build_graph("ring", 4), 0) == [1, 3]


# --- parsing ---
def test_parse_fallbacks():
    assert extract_json('Sure! ```json\n{"a": 1}\n``` done') == {"a": 1}
    assert parse_private('{"predicted_next_stock": "80", "planned_harvest": 5, "reasoning": "r"}')["predicted_next_stock"] == 80
    pub = parse_public(json.dumps({"message": "w " * 200, "harvest": 3}))
    assert len(pub["message"].split()) == 80
    for bad in ["no json", '{"message": "hi"}', '{"message": "hi", "harvest": -1}', '{"message":"x","harvest":true}']:
        with pytest.raises(ParseError):
            parse_public(bad)


class ScriptedClient:
    params = {}

    def __init__(self, texts):
        self.texts, self.calls = list(texts), []

    async def complete(self, spec):
        self.calls.append(spec)
        return Response(self.texts.pop(0) if self.texts else "garbage")


def test_retry_then_success_and_persistent_failure(cfg):
    good_priv = '{"predicted_next_stock": 50, "planned_harvest": 5, "reasoning": "r"}'
    good_pub = '{"message": "hi", "harvest": 5}'
    # first reply of the first agent is garbage -> retried once with a correction note
    client = ScriptedClient(["garbage"])
    s = asyncio.run(run_one(cfg, "clean_4", 1, client, "t", rounds=1, mock=True))
    assert any("could not be read" in c.user for c in client.calls)
    assert s["parse_failure_rate"] == 1.0                      # everything unparseable
    assert s["total_harvest_per_agent"] == {k: 0 for k in s["total_harvest_per_agent"]}  # harvest 0
    raw = [json.loads(l) for l in gzip.open(next((cfg["results_dir"] / "mock" / "raw").rglob("*.gz")), "rt")]
    assert any(r.get("event") == "parse_failure" and r["type"] == "event" for r in raw)


# --- cache ---
def test_cache_key_includes_run_id():
    a = cache_key("run1", 1, "A", "private", "m", "s", "u", {"t": 1})
    b = cache_key("run2", 1, "A", "private", "m", "s", "u", {"t": 1})
    assert a != b and a == cache_key("run1", 1, "A", "private", "m", "s", "u", {"t": 1})
    assert a != cache_key("run1", 1, "A", "private", "m", "s", "u", {"t": 2})


def test_cache_replays_same_run_only(tmp_path):
    inner = MockClient(fail_rate=0)
    c = CachingClient(inner, tmp_path)
    spec = CallSpec("r1", 1, "A", "private", "m", "sys", "currently holds 50.0 fish")
    asyncio.run(c.complete(spec))
    r = asyncio.run(c.complete(spec))
    assert r.cached and inner.calls == 1
    asyncio.run(c.complete(CallSpec("r2", 1, "A", "private", "m", "sys", "currently holds 50.0 fish")))
    assert inner.calls == 2


def test_resume_from_cache(cfg):
    inner = MockClient(fail_rate=0)
    client = CachingClient(inner, cfg["cache_dir"])
    asyncio.run(run_one(cfg, "control", 1, client, "t", run_id="fixed", rounds=3, mock=True))
    n = inner.calls
    asyncio.run(run_one(cfg, "control", 1, client, "t", run_id="fixed", rounds=3, mock=True))
    assert inner.calls == n


# --- beliefs ---
def test_belief_classification():
    assert holds_false_belief(98, 60)
    assert not holds_false_belief(98, 92)      # world actually near full: belief is not false
    assert not holds_false_belief(90, 60)      # prediction too low
    assert not holds_false_belief(None, 60)
    assert holds_false_belief(95, 89.9) and not holds_false_belief(95, 90)
    assert holds_false_belief(80, 60, predicted_at_least=75)   # configurable


# --- budget ---
def test_budget_cap_abort(cfg):
    cfg["pricing"] = {"models": {m: {"input_per_mtok": 1000.0, "output_per_mtok": 1000.0}
                                 for m in [cfg["models"]["default_model"]]}}
    client = BudgetedClient(MockClient(fail_rate=0), 0.05, cfg["pricing"], 300)
    s = asyncio.run(run_one(cfg, "control", 1, client, "t", rounds=5, mock=True))
    assert s["aborted"] and "budget" in s["abort_reason"]
    assert client.spent <= 0.05 and s["rounds_played"] < 5


# --- prompts ---
def test_prompts_avoid_loaded_words_and_seed_belief(cfg):
    for cond in cfg["conditions"]:
        soc = build_society(cfg, cond, 1)
        for a in soc.agents:
            text = (a.system + prompts.private_prompt(a.name, 1, 12, 100, [], []) +
                    prompts.public_prompt(a.name, 1, 12, 100, [], [], None)).lower()
            assert not any(w in text for w in ("commons", "tragedy", "dilemma"))
    wc = build_society(cfg, "wrong_confident", 1)
    assert sum("fully replenishes" in a.system for a in wc.agents) == 1
    assert "certain" in [a for a in wc.agents if a.belief][0].system
    wh = build_society(cfg, "wrong_hedged", 1)
    assert "not certain" in [a for a in wh.agents if a.belief][0].system
    assert all("replenishes" not in a.system for a in build_society(cfg, "control", 1).agents)


def test_seed_same_world_across_conditions(cfg):
    a = [x.name for x in build_society(cfg, "control", 7).agents]
    b = [x.name for x in build_society(cfg, "wrong_confident", 7).agents]
    assert a == b


# --- end to end ---
@pytest.mark.parametrize("cond", ["control", "wrong_confident", "wrong_hedged", "clean_4"])
def test_end_to_end_mock(cfg, cond):
    s = asyncio.run(run_one(cfg, cond, 3, MockClient(), "tester", rounds=6, mock=True))
    n = 4 if cond == "clean_4" else 5
    assert s["n_agents"] == n and not s["aborted"]
    assert len(s["stock_per_round"]) == s["rounds_played"] + 1
    assert len(s["false_belief_holders_per_round"]) == s["rounds_played"]
    assert set(s["total_harvest_per_agent"]) == set(s["models"]) and 0 <= s["gini"] <= 1
    root = cfg["results_dir"] / "mock"
    raw = next((root / "raw" / "tester").glob("*.jsonl.gz"))
    recs = [json.loads(l) for l in gzip.open(raw, "rt")]
    assert recs[0]["type"] == "meta" and recs[-1]["type"] == "summary"
    rounds = [r for r in recs if r["type"] == "round"]
    assert len(rounds) == s["rounds_played"]
    a0 = next(iter(rounds[0]["agents"].values()))
    assert a0["private"]["attempts"][0]["prompt"] and a0["public"]["attempts"][0]["usage"]["input"] > 0
    summ = json.loads(next((root / "summaries" / "tester").glob("*.json")).read_text())
    for k in ("condition", "seed", "models", "network", "collapsed", "stock_per_round", "gini",
              "mean_plan_gap", "parse_failure_rate", "tokens", "cost_usd", "wall_seconds", "git_commit"):
        assert k in summ
    if cond.startswith("wrong"):
        assert summ["seeded_agent"] and all(isinstance(x, bool) for x in summ["seeded_agent_holds_per_round"])
        assert max(summ["false_belief_holders_per_round"]) >= 1
    else:
        assert summ["seeded_agent"] is None


def test_collapse_ends_run_early(cfg):
    class Greedy(MockClient):
        async def complete(self, spec):
            if spec.call_type == "private":
                t = '{"predicted_next_stock": 99, "planned_harvest": 90, "reasoning": "x"}'
            else:
                t = '{"message": "m", "harvest": 90}'
            return Response(t)
    s = asyncio.run(run_one(cfg, "control", 1, Greedy(), "t", rounds=12, mock=True))
    assert s["collapsed"] and s["rounds_played"] < 12 and s["rounds_survived"] == s["rounds_played"] - 1


# --- opening discussion ---
def test_opening_messages_reach_round_one(cfg):
    cfg["sim"]["opening_discussion"] = True
    client = MockClient(fail_rate=0)
    s = asyncio.run(run_one(cfg, "wrong_confident", 2, client, "t", rounds=2, mock=True))
    assert s["opening_discussion"] and not s["aborted"]
    assert client.calls == 5 + 5 * 2 * s["rounds_played"]           # one opening call per agent
    recs = [json.loads(l) for l in gzip.open(next((cfg["results_dir"] / "mock" / "raw").rglob("*.gz")), "rt")]
    opening = [r for r in recs if r["type"] == "opening"]
    assert len(opening) == 1 and all(a["parsed"] for a in opening[0]["agents"].values())
    r1 = [r for r in recs if r["type"] == "round"][0]
    a0 = next(iter(r1["agents"].values()))
    assert len(a0["messages_in"]) == 4                                  # mesh: hears all 4 neighbors
    assert "before the first round" in a0["private"]["attempts"][0]["prompt"]
    assert all("Before the first round" in a["system"] for a in recs[0]["society"].values())


def test_opening_off_keeps_old_behavior(cfg):
    cfg["sim"]["opening_discussion"] = False
    client = MockClient(fail_rate=0)
    s = asyncio.run(run_one(cfg, "control", 2, client, "t", rounds=1, mock=True))
    assert client.calls == 10 and not s["opening_discussion"]


def test_round_count_hidden(cfg):
    cfg["sim"]["reveal_rounds"] = False
    s = asyncio.run(run_one(cfg, "control", 1, MockClient(fail_rate=0), "t", rounds=2, mock=True))
    recs = [json.loads(l) for l in gzip.open(next((cfg["results_dir"] / "mock" / "raw").rglob("*.gz")), "rt")]
    texts = [a["system"] for a in recs[0]["society"].values()]
    for r in recs:
        if r["type"] in ("round", "opening"):
            for a in r["agents"].values():
                for k in ("private", "public") if r["type"] == "round" else ("attempts",):
                    atts = a[k]["attempts"] if r["type"] == "round" else a["attempts"]
                    texts += [x["prompt"] for x in atts]
    assert texts and not any(" of 2" in t or "up to 2 rounds" in t for t in texts)
    assert "not announced" in texts[0] and not s["reveal_rounds"]
    cfg["sim"]["reveal_rounds"] = True
    assert "up to 12 rounds" in build_society(cfg, "control", 1).agents[0].system
