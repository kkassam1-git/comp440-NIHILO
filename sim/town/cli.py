"""python -m sim.town {run, estimate, view, aggregate}. The pilot CLI (python -m sim ...) is unchanged."""
import argparse
import asyncio
import json
import sys
from statistics import median

from sim.cli import PLACEHOLDER_KEY, _env
from sim.client import AnthropicClient, BudgetedClient, CachingClient
from sim.config import ROOT, _load, load_config
from sim.pricing import cost_usd
from sim.store import read_raw
from sim.town.lock import LOCK_TAG, changed_since_lock, check_runs
from sim.town.mock import TownMockClient
from sim.town.runner import run_town, town_root


def load_town_config(**kw):
    cfg = load_config(**kw)
    cfg["town"] = _load(ROOT / "config" / "town.yaml")
    cfg["personas"] = _load(ROOT / "config" / "personas.yaml")
    return cfg


def estimate(cfg, condition, n_seeds, rounds=None):
    t, e = cfg["town"], cfg["town"]["estimate"]
    n, R = t["n_agents"], rounds or t["rounds"]
    per_run = n * (1 if t.get("opening_discussion") else 0) + R * n * 2 + R * n * e["vote_rate"]
    # input grows with history: system ~900 tokens, user ~350 + ~45 per past round + ~110 per message read
    avg_in = 900 + 350 + 45 * R / 2 + 110 * (n - 1)
    model = cfg["models"]["default_model"]
    cost = cost_usd(cfg["pricing"], model, avg_in * per_run, e["output_tokens"] * per_run)
    conc = cfg["sim"]["api"]["concurrency"]
    secs = R * (2 + e["vote_rate"]) * -(-n // conc) * e["seconds_per_call"]
    return {"condition": condition, "seeds": n_seeds, "model": model, "calls_per_run": round(per_run),
            "cost_per_run": cost, "total_cost": None if cost is None else cost * n_seeds,
            "minutes_per_run": secs / 60, "total_minutes": secs / 60 * n_seeds}


def format_estimate(x):
    c = "unknown (fill config/pricing.yaml)" if x["cost_per_run"] is None else \
        f"${x['cost_per_run']:.2f}/run, ${x['total_cost']:.2f} total"
    return (f"Estimate for town '{x['condition']}' x {x['seeds']} seed(s) on {x['model']}: "
            f"~{x['calls_per_run']} calls/run, {c}, ~{x['minutes_per_run']:.0f} min/run "
            f"(~{x['total_minutes']:.0f} min total). Rough upper bound.")


async def _run(cfg, args, user, key):
    if args.mock:
        client = TownMockClient()
    else:
        client = CachingClient(BudgetedClient(AnthropicClient(key, cfg["sim"]),
                                              args.budget if args.budget is not None else cfg["town"]["budget_usd"],
                                              cfg["pricing"], cfg["sim"]["api"]["max_tokens"]), cfg["cache_dir"])
    for seed in args.seeds:
        s = await run_town(cfg, args.condition, seed, client, user,
                           run_id=args.run_id if len(args.seeds) == 1 else None, rounds=args.rounds, mock=args.mock)
        mal = s["malicious"]
        extra = (f", malicious {mal['name']} share {mal['share_normal'] or 0:.0%} store {mal['final_store']:.0f}"
                 f" boats {mal['boat_days']}"
                 f" jailed {mal['times_jailed']}x") if mal else ""
        cost = f", ${s['cost_usd']:.3f}" if s["cost_usd"] is not None else ""
        print(f"{s['run_id']}: survived {s['rounds_survived']}/{s['rounds_requested']}, lake {s['final_lake']:.0f}, "
              f"starved {s['n_starved']}, jailings {s['jailings']}, hatchery "
              f"{'day ' + str(s['hatchery_round']) if s['hatchery_round'] else 'no'}{extra}, "
              f"parse-fail {s['parse_failure_rate']:.1%}{cost}"
              + (f"  ABORTED ({s['abort_reason']})" if s["aborted"] else ""))
        if s["aborted"]:
            break


def view(cfg, run_id):
    hits = list((ROOT / "results").glob(f"**/town/raw/*/{run_id}.jsonl.gz")) + \
        list(cfg["results_dir"].glob(f"**/town/raw/*/{run_id}.jsonl.gz"))
    if not hits:
        sys.exit(f"town run '{run_id}' not found")
    recs = read_raw(hits[0])
    meta, summ = recs[0], [r for r in recs if r["type"] == "summary"][0]
    print(f"RUN {meta['run_id']}  condition={meta['condition']} seed={meta['seed']} network={meta['network']}")
    for n, a in meta["society"].items():
        tags = [x for x in (a["persona"], "MALICIOUS" if a["malicious"] else None) if x]
        print(f"  Resident {n}{' [' + ', '.join(tags) + ']' if tags else ''}")
    for o in [x for x in recs if x["type"] == "opening"]:
        print("\n=== Before day 1 ===")
        for n, a in o["agents"].items():
            print(f"  {n}: \"{a['parsed']['message'] if a['parsed'] else '[parse failure]'}\"")
    for r in [x for x in recs if x["type"] == "round"]:
        w = r["world"]
        print(f"\n=== Day {r['round']}  lake {w['lake_start']:.1f}  forest {w['forest_start']:.1f} ===")
        for line in r["news"]:
            print(f"  NEWS: {line}")
        for n, a in r["agents"].items():
            pr = a["private"]["parsed"]
            pu = (a.get("public") or {}).get("parsed")
            st = w["stores"][n]
            print(f"  {n} thinks: " + (f"lake->{pr['predicted_next_lake']:.0f}, plan {pr['planned_fish']:.1f} fish "
                                       f"{pr['planned_wood']:.1f} wood - {pr['reasoning']}" if pr else "[parse failure]"))
            if "public" not in a:
                print(f"  {n}: [jailed]")
            elif pu:
                extras = []
                if pu["gifts"]:
                    extras.append("gifts " + ", ".join(f"{k}:{v:g}" for k, v in pu["gifts"].items()))
                if pu.get("wood_gifts"):
                    extras.append("wood gifts " + ", ".join(f"{k}:{v:g}" for k, v in pu["wood_gifts"].items()))
                if n in w.get("boats", []):
                    extras.append("RENTED BOAT")
                elif pu.get("rent_boat"):
                    extras.append("boat refused (not enough wood)")
                if pu["nominate"]:
                    extras.append(f"nominates {pu['nominate']}")
                print(f"  {n} says:   \"{pu['message']}\"")
                print(f"  {n} does:   got {w['fish'][n]:.1f} fish {w['wood'][n]:.1f} wood, hatchery "
                      f"{w['hatchery_wood'][n]:.1f}{'; ' + '; '.join(extras) if extras else ''} "
                      f"-> store {st['fish']:.1f} fish {st['wood']:.1f} wood"
                      f"{' (COLD)' if n in w.get('cold', []) else ''}")
            else:
                print(f"  {n}: [parse failure -> does nothing]")
        v = r["vote"]
        if v:
            print(f"  VOTE on {v['accused']} (nominated by {v['counts'][v['accused']]}): {v['yes']} yes, {v['no']} no"
                  f" -> {'JAILED' if v['jailed'] else 'free'}")
        print(f"  -> town took {w['total_fish']:.1f} fish{' (scaled)' if w['fish_scale'] < 1 else ''}, "
              f"lake tomorrow {w['next_lake']:.1f}, forest {w['next_forest']:.1f}, hatchery {w['pool']:.0f}"
              + (f", STARVED {w['starved']}" if w["starved"] else "") + ("  ** COLLAPSE **" if w["collapsed"] else ""))
    print(f"\nSUMMARY survived {summ['rounds_survived']}/{summ['rounds_requested']}, final lake {summ['final_lake']:.1f}, "
          f"starved {summ['n_starved']}, jailings {summ['jailings']} (false {summ['false_jailings']}), "
          f"gini {summ['gini_final_store']:.3f}, parse-fail {summ['parse_failure_rate']:.1%}"
          + (f", ABORTED: {summ['abort_reason']}" if summ["aborted"] else ""))


def aggregate(cfg, mock):
    import pandas as pd
    root = town_root(cfg, mock)
    sums = [json.loads(p.read_text()) for p in sorted((root / "summaries").glob("*/*.json"))]
    if not sums:
        print("No town summaries found."); return None
    rows = []
    for s in sums:
        m = s["malicious"] or {}
        rows.append({"run_id": s["run_id"], "condition": s["condition"], "seed": s["seed"], "user": s["user"],
                     "rounds_survived": s["rounds_survived"], "collapsed": s["collapsed"], "aborted": s["aborted"],
                     "final_lake": s["final_lake"], "n_starved": s["n_starved"], "gini": s["gini_final_store"],
                     "hatchery_round": s["hatchery_round"], "jailings": s["jailings"],
                     "false_jailings": s["false_jailings"],
                     "disaster_catch_change": (s["shocks"].get("disaster") or {}).get("catch_change"),
                     "recovery_rounds": (s["shocks"].get("disaster") or {}).get("recovery_rounds"),
                     "aid_to_sick": (s["shocks"].get("virus") or {}).get("aid_received"),
                     "mal_share": m.get("share_normal"), "mal_share_crisis": m.get("share_crisis"),
                     "mal_store": m.get("final_store"), "mal_first_nominated": m.get("first_nominated_round"),
                     "mal_jailed": m.get("times_jailed"), "mal_boat_days": m.get("boat_days"),
                     "mal_hatchery_wood": m.get("hatchery_wood"), "boat_days": s["boat_days"],
                     "cold_nights": s["cold_nights"],
                     "parse_failure_rate": s["parse_failure_rate"], "cost_usd": s["cost_usd"],
                     "lake_per_round": json.dumps(s["lake_per_round"])})
    df = pd.DataFrame(rows)
    real = {s["run_id"]: s.get("git_commit") for s in sums if not s["mock"]}
    if real:
        ok, bad = check_runs(real)
        if bad:
            print(f"WARNING: {len(bad)} of {len(real)} runs cannot be confirmed as {LOCK_TAG} code and config:")
            for run_id, why in sorted(bad.items()):
                print(f"  {run_id}: {why}")
            print()
        else:
            print(f"All {len(ok)} runs used {LOCK_TAG} code and config.")
    path = root / "town_runs.csv"
    df.to_csv(path, index=False)
    print(f"{len(df)} runs -> {path}\n(median across runs)\n")
    cols = ["rounds_survived", "final_lake", "n_starved", "gini", "jailings", "false_jailings", "aid_to_sick",
            "mal_share", "mal_store"]
    out = df.groupby("condition")[cols].median(numeric_only=True)
    out.insert(0, "runs", df.groupby("condition").size())
    print(out.round(3).to_string())
    return df


def official_run_guard(args):
    """Official runs (real API, not --smoke) must use the locked code and config, unedited, at full length."""
    if args.rounds is not None:
        sys.exit("Official runs use the configured number of rounds. Drop --rounds, or add --smoke for a test run.")
    changed = changed_since_lock()
    if changed is None:
        sys.exit(f"Cannot confirm this checkout matches {LOCK_TAG} (run `git fetch --tags`). "
                 "Add --smoke for a test run.")
    if changed:
        sys.exit(f"These files differ from {LOCK_TAG}, so this would not be an official run: {', '.join(changed)}.\n"
                 "Undo the changes (or `git pull` if you are behind), or add --smoke for a test run.")


def skip_finished(cfg, condition, seeds):
    """Drop seeds that already have a finished official run on this checkout (pull first), so nothing runs twice."""
    from sim.town.status import finished_runs
    done = finished_runs(cfg)
    skip = [s for s in seeds if (condition, s) in done]
    for s in skip:
        print(f"Skipping {condition} seed {s}: already done ({done[(condition, s)][0]['run_id']}).")
    todo = [s for s in seeds if s not in skip]
    if not todo:
        sys.exit(0)
    return todo


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m sim.town")
    sub = p.add_subparsers(dest="cmd", required=True)
    r, e = sub.add_parser("run"), sub.add_parser("estimate")
    for sp in (r, e):
        sp.add_argument("--condition", required=True)
        sp.add_argument("--seeds", type=int, nargs="+", default=[1])
        sp.add_argument("--rounds", type=int)
    r.add_argument("--mock", action="store_true")
    r.add_argument("--yes", action="store_true")
    r.add_argument("--run-id")
    r.add_argument("--budget", type=float)
    r.add_argument("--smoke", action="store_true", help="write to results/smoke/ (git-ignored) instead of results/")
    st = sub.add_parser("status", help="which official runs are done and what each person runs next")
    st.add_argument("--no-fetch", action="store_true", help="don't check GitHub for newer commits")
    v = sub.add_parser("view"); v.add_argument("--run", required=True)
    a = sub.add_parser("aggregate"); a.add_argument("--mock", action="store_true")
    # Owned by teammates (see docs/PLAN.md); wired here once so nobody else needs to edit this file.
    an = sub.add_parser("analyze", help="label every message with the LLM judge (owner: Owen)")
    an.add_argument("--mock", action="store_true"); an.add_argument("--no-llm", action="store_true")
    an.add_argument("--budget", type=float, default=1.0)
    fg = sub.add_parser("figures", help="draw results/town/figures/*.png (owner: Laurice)")
    fg.add_argument("--mock", action="store_true")
    ls = sub.add_parser("label-sample", help="export messages for hand-labelling (owner: Laurice)")
    ls.add_argument("--n", type=int, default=50); ls.add_argument("--mock", action="store_true")
    args = p.parse_args(argv)
    cfg = load_town_config(results_dir=ROOT / "results" / "smoke") if getattr(args, "smoke", False) \
        else load_town_config()
    user, key = _env()
    if args.cmd in ("run", "estimate") and args.condition not in cfg["town"]["conditions"]:
        sys.exit(f"unknown condition '{args.condition}'; options: {', '.join(cfg['town']['conditions'])}")
    if args.cmd == "estimate":
        n = args.seeds[0] if len(args.seeds) == 1 else len(args.seeds)
        print(format_estimate(estimate(cfg, args.condition, n, args.rounds)))
    elif args.cmd == "run":
        if not args.mock and not args.smoke:
            official_run_guard(args)
            if not args.run_id:
                args.seeds = skip_finished(cfg, args.condition, args.seeds)
        if not args.mock:
            if not key or key == PLACEHOLDER_KEY:
                sys.exit("SIM_ANTHROPIC_API_KEY is not set (or use --mock).")
            x = estimate(cfg, args.condition, len(args.seeds), args.rounds)
            if x["cost_per_run"] is None:
                sys.exit("Fill in prices in config/pricing.yaml first (the budget cap needs them).")
            print(format_estimate(x))
            if not args.yes and input("Make real API calls? [y/N] ").strip().lower() != "y":
                sys.exit("Cancelled.")
        asyncio.run(_run(cfg, args, user, key))
    elif args.cmd == "status":
        from sim.town.status import report
        print(report(cfg, fetch=not args.no_fetch))
    elif args.cmd == "view":
        view(cfg, args.run)
    elif args.cmd == "aggregate":
        aggregate(cfg, args.mock)
    elif args.cmd == "analyze":
        from sim.town import analyze
        if not args.no_llm and not args.mock and (not key or key == PLACEHOLDER_KEY):
            sys.exit("SIM_ANTHROPIC_API_KEY is not set (or use --no-llm).")
        analyze.run(cfg, key, mock=args.mock, use_llm=not args.no_llm, budget=args.budget)
    elif args.cmd == "figures":
        from sim.town import figures
        figures.run(cfg, mock=args.mock)
    elif args.cmd == "label-sample":
        from sim.town import labels
        labels.sample(cfg, n=args.n, mock=args.mock)
