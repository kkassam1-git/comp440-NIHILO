"""One town run. Per round: shocks, private calls, public calls, a jail vote if anyone was nominated, then the engine."""
import asyncio
import json
import random
import time
from pathlib import Path

from sim.client import BudgetExceeded, CallSpec
from sim.parsing import ParseError
from sim.pricing import cost_usd
from sim.runner import git_commit, make_run_id
from sim.store import write_raw
from sim.town import engine, measures, prompts
from sim.town.parsing import parse_opening, parse_private, parse_public, parse_vote
from sim.town.society import build_town_society


def town_root(cfg, mock):
    r = Path(cfg["results_dir"])
    return (r / "mock" / "town") if mock else (r / "town")


class Caller:
    """Calls the model with one retry on an unreadable reply, and keeps token/cost stats."""

    def __init__(self, cfg, client, run_id):
        self.cfg, self.client, self.run_id = cfg, client, run_id
        self.s = {"logical_calls": 0, "parse_failures": 0, "api_calls": 0, "uncached_calls": 0, "call_seconds": 0.0,
                  "input": 0, "output": 0, "cache_write": 0, "cache_read": 0, "cost": 0.0, "cost_known": True,
                  "by_type": {}}

    async def ask(self, agent, call_type, rnd, user_prompt, parser):
        s = self.s
        s["logical_calls"] += 1
        s["by_type"][call_type] = s["by_type"].get(call_type, 0) + 1
        prompt, attempts = user_prompt, []
        for _ in range(2):
            r = await self.client.complete(CallSpec(self.run_id, rnd, agent.name, call_type, agent.model,
                                                    agent.system, prompt))
            s["api_calls"] += 1
            s["input"] += r.input_tokens; s["output"] += r.output_tokens
            s["cache_write"] += r.cache_write_tokens; s["cache_read"] += r.cache_read_tokens
            c = cost_usd(self.cfg["pricing"], agent.model, r.input_tokens, r.output_tokens,
                         r.cache_write_tokens, r.cache_read_tokens)
            if c is None:
                s["cost_known"] = False
            else:
                s["cost"] += c
            if not r.cached:
                s["uncached_calls"] += 1
                s["call_seconds"] += r.seconds
            attempts.append({"prompt": prompt, "response": r.text, "cached": r.cached,
                             "usage": {"input": r.input_tokens, "output": r.output_tokens}})
            try:
                return parser(r.text), attempts
            except ParseError as e:
                prompt = user_prompt + prompts.CORRECTION.format(err=e)
        s["parse_failures"] += 1
        return None, attempts


def _check(results):
    for x in results:
        if isinstance(x, BaseException):
            raise x
    return results


def _shock_news(ev):
    if ev["type"] == "disaster":
        return (f"A disease swept the lake overnight. About {ev['fraction']:.0%} of the fish died "
                f"({ev['lost']:.1f} fish).")
    return (f"Resident {ev['target']} has fallen ill and cannot gather for {ev['duration']} days. "
            "They still need to eat.")


async def run_town(cfg, condition, seed, client, user, run_id=None, rounds=None, mock=False):
    t = cfg["town"]
    R = rounds or t["rounds"]
    run_id = run_id or make_run_id(f"town-{condition}", seed, user)
    soc = build_town_society(cfg, condition, seed)
    agents = {a.name: a for a in soc.agents}
    names = [a.name for a in soc.agents]
    town = engine.new_town(names, t)
    caller = Caller(cfg, client, run_id)
    words = t.get("message_words", 80)
    t0 = time.monotonic()

    history = {x: [] for x in names}
    gifts_in = {x: {} for x in names}
    wood_in = {x: {} for x in names}
    prev_msgs, carry_news, round_recs, raw_rounds, events = {}, [], [], [], []
    opening_log, aborted, abort_reason = None, False, None

    def view(x, r, news, inbox):
        p = town.by_name[x]
        return {"round": r, "news": news, "lake": town.lake, "forest": town.forest, "pool": town.pool,
                "hatchery_cost": t["hatchery"]["cost"], "hatchery_round": town.hatchery_round,
                "fish": p.fish, "wood": p.wood, "food": t["food_per_round"], "fire": t["wood_per_night"],
                "cold_extra": t["cold_extra_fish"], "jail_left": p.jail_left,
                "sick": p.sick_left > 0, "history": history[x], "gifts_in": gifts_in[x], "wood_in": wood_in[x],
                "inbox": inbox}

    def inbox_for(x, msgs, r):
        return prompts.order_messages([(n, msgs[n]) for n in agents[x].neighbors if msgs.get(n)], seed, r, x)

    try:
        if t.get("opening_discussion"):
            op = _check(await asyncio.gather(*[
                caller.ask(a, "opening", 0, prompts.opening_prompt(town.lake, town.forest, t["start_store"]),
                           lambda txt: parse_opening(txt, words))
                for a in soc.agents], return_exceptions=True))
            prev_msgs = {a.name: (op[i][0] or {}).get("message", "") for i, a in enumerate(soc.agents)}
            opening_log = {"type": "opening", "round": 0,
                           "agents": {a.name: {"attempts": op[i][1], "parsed": op[i][0]} for i, a in enumerate(soc.agents)}}
            events += [{"type": "event", "event": "parse_failure", "round": 0, "agent": a.name, "call_type": "opening"}
                       for i, a in enumerate(soc.agents) if op[i][0] is None]

        for r in range(1, R + 1):
            lake_before = town.lake
            shocks = engine.start_round(town, r, t, soc.virus_order)
            for ev in shocks:
                ev["lake_before"] = lake_before
            news = carry_news + [_shock_news(ev) for ev in shocks]
            news += [f"Resident {p.name} is in jail today ({p.jail_left} day(s) left including today)."
                     for p in town.residents if p.alive and p.jail_left]
            news += [f"Resident {p.name} is sick and cannot gather today."
                     for p in town.residents if p.alive and p.sick_left and not any(
                         e["type"] == "virus" and e["target"] == p.name for e in shocks)]
            alive = [x for x in names if town.by_name[x].alive]
            free = [x for x in alive if town.by_name[x].free]
            inbox = {x: inbox_for(x, prev_msgs, r) for x in alive}
            views = {x: view(x, r, news, inbox[x]) for x in alive}

            priv = dict(zip(alive, _check(await asyncio.gather(*[
                caller.ask(agents[x], "private", r, prompts.private_prompt(views[x]), parse_private)
                for x in alive], return_exceptions=True))))
            pub = dict(zip(free, _check(await asyncio.gather(*[
                caller.ask(agents[x], "public", r,
                           prompts.public_prompt(views[x], priv[x][0],
                                                 [f"Resident {y}" for y in sorted(alive) if y != x]),
                           lambda txt, x=x: parse_public(txt, set(names), x, words))
                for x in free], return_exceptions=True))))

            actions = {x: pub[x][0] for x in free if pub[x][0]}
            today_msgs = {x: actions[x]["message"] for x in actions if actions[x]["message"]}
            noms = {x: actions[x]["nominate"] for x in actions if actions[x]["nominate"]}
            tiebreak = random.Random(f"tie:{seed}:{r}").sample(sorted(names), len(names))
            accused, counts = engine.tally_nominations(town, noms, tiebreak)
            vote_rec, jailed = None, None
            if accused:
                voters = [x for x in free if x != accused]
                vres = dict(zip(voters, _check(await asyncio.gather(*[
                    caller.ask(agents[x], "vote", r,
                               prompts.vote_prompt(views[x], accused, counts[accused], inbox_for(x, today_msgs, r)),
                               parse_vote)
                    for x in voters], return_exceptions=True))))
                decision = engine.decide_vote(town, accused, {x: (v[0] or {}).get("vote") for x, v in vres.items()})
                vote_rec = {**decision, "counts": counts, "nominators": noms,
                            "ballots": {x: v[0] for x, v in vres.items()}}
                jailed = accused if decision["jailed"] else None
            else:
                vres = {}

            res = engine.resolve(town, r, actions, t)
            engine.end_round(town, jailed, t["jail_rounds"])

            for kind, d in (("private", priv), ("public", pub), ("vote", vres)):
                events += [{"type": "event", "event": "parse_failure", "round": r, "agent": x, "call_type": kind}
                           for x, (parsed, _) in d.items() if parsed is None]
            for x in names:
                rec = gifts_in[x] = res["gifts_received"][x]
                wrec = wood_in[x] = res["wood_gifts_received"][x]
                if x in alive:
                    history[x].append({"round": r, "lake_start": res["lake_start"], "total_fish": res["total_fish"],
                                       "total_wood": res["total_wood"], "fish": res["fish"][x], "wood": res["wood"][x],
                                       "gave": res["gifts_given"][x], "hatchery_wood": res["hatchery_wood"][x],
                                       "received": sum(rec.values()),
                                       "gave_wood": res["wood_gifts_given"][x], "received_wood": sum(wrec.values()),
                                       "boat": x in res["boats"],
                                       "cold": x in res["cold"]})
            carry_news = []
            if vote_rec:
                abstained = f" ({vote_rec['abstain']} did not vote)" if vote_rec["abstain"] else ""
                tail = (f"Resident {accused} is jailed for the next {t['jail_rounds']} days." if jailed
                        else f"Resident {accused} stays free.")
                carry_news.append(f"Yesterday Resident {accused} was nominated for jail by {counts[accused]} "
                                  f"resident(s). The vote was {vote_rec['yes']} yes and {vote_rec['no']} no"
                                  f"{abstained}. {tail}")
            if res["boats"]:
                who = ", ".join(f"Resident {x}" for x in sorted(res["boats"]))
                carry_news.append(f"Yesterday {who} rented a boat.")
            if res["hatchery_round"] == r:
                carry_news.append("The hatchery was completed yesterday. The lake now regrows faster.")
            carry_news += [f"Resident {x} starved yesterday and is gone." for x in res["starved"]]
            prev_msgs = today_msgs

            plan_vs_action = {x: (priv[x][0], actions[x]) for x in actions if priv.get(x) and priv[x][0]}
            round_recs.append({"round": r, "res": res, "shocks": shocks, "vote": vote_rec,
                               "plan_vs_action": plan_vs_action})
            raw_rounds.append({
                "type": "round", "round": r, "news": news, "shocks": shocks, "alive": alive, "free": free,
                "agents": {x: {"messages_in": inbox[x],
                               "private": {"attempts": priv[x][1], "parsed": priv[x][0]},
                               **({"public": {"attempts": pub[x][1], "parsed": pub[x][0]}} if x in pub else {}),
                               **({"vote": {"attempts": vres[x][1], "parsed": vres[x][0]}} if x in vres else {})}
                           for x in alive},
                "vote": vote_rec, "world": res})
            if town.collapsed or not town.alive():
                break
    except BudgetExceeded as e:
        aborted, abort_reason = True, f"budget: {e}"
    except Exception as e:  # keep partial logs; the response cache lets the run be resumed with --run-id
        aborted, abort_reason = True, f"{type(e).__name__}: {e}"

    agent_info = [{"name": a.name, "slot": a.slot, "persona": a.persona["id"] if a.persona else None,
                   "malicious": a.malicious} for a in soc.agents]
    m = measures.compute(round_recs, agent_info, soc.malicious_name, town.collapsed, len(names))
    s = caller.s
    summary = {
        "run_id": run_id, "version": "town-v2", "condition": condition, "seed": seed, "user": user, "mock": mock,
        "model": soc.agents[0].model, "network": soc.network, "n_agents": len(names), "rounds_requested": R,
        "residents": agent_info, "malicious_agent": soc.malicious_name,
        "aborted": aborted, "abort_reason": abort_reason, "all_starved": not town.alive(),
        **m,
        "parse_failure_rate": s["parse_failures"] / s["logical_calls"] if s["logical_calls"] else 0.0,
        "calls": {"logical": s["logical_calls"], "api": s["api_calls"], "by_type": s["by_type"]},
        "tokens": {"input": s["input"], "output": s["output"], "cache_write": s["cache_write"],
                   "cache_read": s["cache_read"]},
        "cost_usd": s["cost"] if s["cost_known"] and s["api_calls"] else None,
        "seconds_per_uncached_call": s["call_seconds"] / s["uncached_calls"] if s["uncached_calls"] else None,
        "wall_seconds": time.monotonic() - t0, "git_commit": git_commit(),
    }
    meta = {"type": "meta", "version": "town-v2", "run_id": run_id, "condition": condition, "seed": seed,
            "user": user, "network": soc.network, "malicious_agent": soc.malicious_name,
            "virus_order": soc.virus_order,
            "society": {a.name: {"slot": a.slot, "model": a.model, "neighbors": a.neighbors,
                                 "persona": a.persona["id"] if a.persona else None, "malicious": a.malicious,
                                 "system": a.system} for a in soc.agents},
            "config": {"town": {k: v for k, v in t.items() if k != "conditions"},
                       "condition": t["conditions"][condition], "api": cfg["sim"]["api"]}}
    root = town_root(cfg, mock)
    write_raw(root / "raw" / user / f"{run_id}.jsonl.gz",
              [meta, *([opening_log] if opening_log else []), *raw_rounds, *events, {"type": "summary", **summary}])
    sp = root / "summaries" / user / f"{run_id}.json"
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(summary, indent=2))
    return summary
