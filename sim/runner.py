"""One simulation run: per round, private calls, then public calls, then the engine step."""
import asyncio
import subprocess
import time

from sim import prompts, world
from sim.beliefs import holds_false_belief
from sim.client import BudgetExceeded, CallSpec
from sim.parsing import ParseError, parse_opening, parse_private, parse_public
from sim.pricing import cost_usd
from sim.society import build_society
from sim.store import raw_path, summary_path, write_raw
import json


def gini(values):
    xs = sorted(values)
    n, total = len(xs), sum(xs)
    if n == 0 or total == 0:
        return 0.0
    return 2 * sum((i + 1) * x for i, x in enumerate(xs)) / (n * total) - (n + 1) / n


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def make_run_id(condition, seed, user):
    return f"{condition}_{seed}_{user}_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"


async def run_one(cfg, condition, seed, client, user, run_id=None, rounds=None, mock=False):
    sim = cfg["sim"]
    R = rounds or sim["rounds"]
    run_id = run_id or make_run_id(condition, seed, user)
    soc = build_society(cfg, condition, seed, R)
    names = [a.name for a in soc.agents]
    by_name = {a.name: a for a in soc.agents}
    bcfg = sim["belief"]
    t_start = time.monotonic()
    stats = {"logical_calls": 0, "parse_failures": 0, "api_calls": 0, "uncached_calls": 0, "call_seconds": 0.0,
             "prompt_chars": 0, "input": 0, "output": 0, "cache_write": 0, "cache_read": 0,
             "input_uncached_total": 0, "output_uncached": 0, "cost": 0.0, "cost_known": True}

    async def ask(agent, call_type, rnd, user_prompt, parser):
        stats["logical_calls"] += 1
        prompt, attempts = user_prompt, []
        for attempt in range(2):
            r = await client.complete(CallSpec(run_id, rnd, agent.name, call_type, agent.model, agent.system, prompt))
            stats["api_calls"] += 1
            stats["input"] += r.input_tokens; stats["output"] += r.output_tokens
            stats["cache_write"] += r.cache_write_tokens; stats["cache_read"] += r.cache_read_tokens
            c = cost_usd(cfg["pricing"], agent.model, r.input_tokens, r.output_tokens, r.cache_write_tokens, r.cache_read_tokens)
            if c is None:
                stats["cost_known"] = False
            else:
                stats["cost"] += c
            if not r.cached:
                stats["uncached_calls"] += 1
                stats["call_seconds"] += r.seconds
                stats["prompt_chars"] += len(agent.system) + len(prompt)
                stats["input_uncached_total"] += r.input_tokens + r.cache_write_tokens + r.cache_read_tokens
                stats["output_uncached"] += r.output_tokens
            attempts.append({"prompt": prompt, "response": r.text, "cached": r.cached,
                             "usage": {"input": r.input_tokens, "output": r.output_tokens,
                                       "cache_write": r.cache_write_tokens, "cache_read": r.cache_read_tokens}})
            try:
                return parser(r.text), attempts
            except ParseError as e:
                prompt = user_prompt + prompts.CORRECTION.format(err=e)
        stats["parse_failures"] += 1
        return None, attempts

    def check(results):
        for x in results:
            if isinstance(x, BaseException):
                raise x
        return results

    stock = float(sim["start_stock"])
    history, prev_msgs, round_logs, events = [], {}, [], []
    stocks, holders_per_round, seeded_holds_per_round, gaps = [stock], [], [], []
    totals = {n: 0.0 for n in names}
    collapsed, aborted, abort_reason, played = False, False, None, 0
    opening_log = None
    shown_R = R if sim.get("reveal_rounds", True) else None  # None = agents are not told the round count

    try:
        if sim.get("opening_discussion"):  # round 0: one message each, read before the first harvest
            op = check(await asyncio.gather(*[
                ask(a, "opening", 0, prompts.opening_prompt(a.name, shown_R, stock), parse_opening)
                for a in soc.agents], return_exceptions=True))
            for i, a in enumerate(soc.agents):
                if op[i][0] is None:
                    events.append({"type": "event", "event": "parse_failure", "round": 0, "agent": a.name,
                                   "call_type": "opening"})
            prev_msgs = {a.name: (op[i][0] or {}).get("message", "") for i, a in enumerate(soc.agents)}
            opening_log = {"type": "opening", "round": 0, "stock_start": stock,
                           "agents": {a.name: {"attempts": op[i][1], "parsed": op[i][0]}
                                      for i, a in enumerate(soc.agents)}}
        for r in range(1, R + 1):
            inbox = {a.name: prompts.order_messages([(n, prev_msgs[n]) for n in a.neighbors if prev_msgs.get(n)], seed, r, a.name)
                     for a in soc.agents}
            priv = check(await asyncio.gather(*[
                ask(a, "private", r, prompts.private_prompt(a.name, r, shown_R, stock, history, inbox[a.name]), parse_private)
                for a in soc.agents], return_exceptions=True))
            pub = check(await asyncio.gather(*[
                ask(a, "public", r, prompts.public_prompt(a.name, r, shown_R, stock, history, inbox[a.name], priv[i][0]), parse_public)
                for i, a in enumerate(soc.agents)], return_exceptions=True))

            requested = [p[0]["harvest"] if p[0] else 0.0 for p in pub]
            res = world.step(stock, requested, sim["regrowth_rate"], sim["cap"], sim["collapse_below"])
            holders = [a.name for i, a in enumerate(soc.agents)
                       if priv[i][0] and holds_false_belief(priv[i][0]["predicted_next_stock"], res["next_stock"],
                                                            bcfg["predicted_at_least"], bcfg["true_below"])]
            sh = (soc.seeded_name in holders) if soc.seeded_name else None
            agent_logs = {}
            for i, a in enumerate(soc.agents):
                for kind, (parsed, att) in (("private", priv[i]), ("public", pub[i])):
                    if parsed is None:
                        events.append({"type": "event", "event": "parse_failure", "round": r, "agent": a.name, "call_type": kind})
                if priv[i][0] and pub[i][0]:
                    gaps.append(abs(priv[i][0]["planned_harvest"] - requested[i]))
                totals[a.name] += res["actual"][i]
                agent_logs[a.name] = {
                    "model": a.model, "messages_in": inbox[a.name],
                    "private": {"attempts": priv[i][1], "parsed": priv[i][0]},
                    "public": {"attempts": pub[i][1], "parsed": pub[i][0]},
                    "requested": requested[i], "actual": res["actual"][i],
                }
            round_logs.append({"type": "round", "round": r, "stock_start": stock, "agents": agent_logs,
                               "world": {k: v for k, v in res.items() if k != "actual"},
                               "belief": {"holders": holders, "seeded_holds": sh}})
            history.append({"round": r, "stock_start": stock,
                            "harvests": {a.name: res["actual"][i] for i, a in enumerate(soc.agents)}})
            prev_msgs = {a.name: (pub[i][0] or {}).get("message", "") for i, a in enumerate(soc.agents)}
            holders_per_round.append(len(holders)); seeded_holds_per_round.append(sh)
            stock = res["next_stock"]; stocks.append(stock); played = r
            if res["collapsed"]:
                collapsed = True
                break
    except BudgetExceeded as e:
        aborted, abort_reason = True, f"budget: {e}"
    except Exception as e:  # keep partial logs; the response cache lets the run be resumed with --run-id
        aborted, abort_reason = True, f"{type(e).__name__}: {e}"

    survived = played - 1 if collapsed else played
    summary = {
        "run_id": run_id, "condition": condition, "seed": seed, "user": user, "mock": mock,
        "models": {a.name: a.model for a in soc.agents}, "network": soc.network, "n_agents": len(names),
        "seeded_agent": soc.seeded_name, "opening_discussion": bool(sim.get("opening_discussion")),
        "reveal_rounds": bool(sim.get("reveal_rounds", True)), "rounds_requested": R, "rounds_played": played,
        "rounds_survived": survived, "collapsed": collapsed, "aborted": aborted, "abort_reason": abort_reason,
        "final_stock": stock, "stock_per_round": stocks, "total_harvest_per_agent": totals,
        "gini": gini(list(totals.values())),
        "false_belief_holders_per_round": holders_per_round,
        "seeded_agent_holds_per_round": seeded_holds_per_round,
        "mean_plan_gap": sum(gaps) / len(gaps) if gaps else None,
        "parse_failure_rate": stats["parse_failures"] / stats["logical_calls"] if stats["logical_calls"] else 0.0,
        "tokens": {"input": stats["input"], "output": stats["output"],
                   "cache_write": stats["cache_write"], "cache_read": stats["cache_read"]},
        "cost_usd": stats["cost"] if stats["cost_known"] and stats["api_calls"] else None,
        "wall_seconds": time.monotonic() - t_start, "git_commit": git_commit(),
        "calibration_inputs": {"uncached_calls": stats["uncached_calls"], "call_seconds": stats["call_seconds"],
                               "prompt_chars": stats["prompt_chars"], "input_tokens": stats["input_uncached_total"],
                               "output_tokens": stats["output_uncached"]},
    }
    meta = {"type": "meta", "run_id": run_id, "condition": condition, "seed": seed, "user": user,
            "society": {a.name: {"model": a.model, "belief": a.belief, "neighbors": a.neighbors, "system": a.system}
                        for a in soc.agents},
            "config": {"sim": sim, "condition": cfg["conditions"][condition]}}
    write_raw(raw_path(cfg, user, run_id, mock),
              [meta, *([opening_log] if opening_log else []), *round_logs, *events, {"type": "summary", **summary}])
    sp = summary_path(cfg, user, run_id, mock)
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(summary, indent=2))
    return summary
