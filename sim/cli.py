import argparse
import asyncio
import os
import re
import sys

from dotenv import load_dotenv

from sim import aggregate, analyze, calibration, estimate as est, interactions, plot, view
from sim.client import AnthropicClient, BudgetedClient, CachingClient, MockClient
from sim.config import ROOT, load_config
from sim.runner import run_one

PLACEHOLDER_KEY = "paste-your-key-here"


def _env():
    load_dotenv(ROOT / ".env")  # each user's own local file; never read by anything but this process
    user = re.sub(r"[^A-Za-z0-9_-]", "_", os.environ.get("SIM_USER", "anon")) or "anon"
    return user, os.environ.get("SIM_ANTHROPIC_API_KEY")


def _real_checks(cfg, condition, key):
    if not key or key == PLACEHOLDER_KEY:
        sys.exit("SIM_ANTHROPIC_API_KEY is not set. Copy .env.example to .env and edit it (or use --mock).")
    models = set(cfg["models"].get("agent_models") or [cfg["models"]["default_model"]])
    models |= set(cfg["conditions"][condition].get("agent_models") or [])
    if any(m.startswith("REPLACE") for m in models):
        sys.exit("Set a real model ID in config/models.yaml first (see docs.claude.com).")
    for m in models:
        p = (cfg["pricing"].get("models") or {}).get(m) or {}
        if p.get("input_per_mtok") is None or p.get("output_per_mtok") is None:
            sys.exit(f"Fill in input/output prices for '{m}' in config/pricing.yaml (the budget cap needs them).")


async def _run(cfg, args, user, key):
    sim = cfg["sim"]
    if args.mock:
        client = MockClient()
    else:
        raw = AnthropicClient(key, sim)
        client = CachingClient(BudgetedClient(raw, args.budget if args.budget is not None else sim["budget_usd"],
                                              cfg["pricing"], sim["api"]["max_tokens"]), cfg["cache_dir"])
    done = []
    for seed in args.seeds:
        s = await run_one(cfg, args.condition, seed, client, user, run_id=args.run_id if len(args.seeds) == 1 else None,
                          rounds=args.rounds, mock=args.mock)
        done.append(s)
        flag = f"  ABORTED ({s['abort_reason']})" if s["aborted"] else ""
        print(f"{s['run_id']}: survived {s['rounds_survived']}/{s['rounds_requested']} rounds, "
              f"final stock {s['final_stock']:.1f}, gini {s['gini']:.3f}, parse-fail {s['parse_failure_rate']:.1%}{flag}")
        if s["aborted"]:
            break
    if not args.mock:
        calibration.update(cfg, done)
    return done


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m sim")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); e = sub.add_parser("estimate")
    for sp in (r, e):
        sp.add_argument("--condition", required=True)
        sp.add_argument("--seeds", type=int, nargs="+", default=[1],
                        help="run: seed values (1 2 3). estimate: a count (3) or a seed list")
        sp.add_argument("--rounds", type=int)
    r.add_argument("--mock", action="store_true")
    r.add_argument("--yes", action="store_true", help="skip the y/n confirmation")
    r.add_argument("--run-id", help="reuse a run id to resume an interrupted run from the cache")
    r.add_argument("--budget", type=float, help="override budget_usd for this session")
    for name in ("aggregate", "plot"):
        sp = sub.add_parser(name); sp.add_argument("--mock", action="store_true", help="read results/mock instead")
    an = sub.add_parser("analyze", help="label every message (heuristic + LLM judge) -> results/analysis/messages.csv")
    an.add_argument("--no-llm", action="store_true", help="heuristic labels only, no API calls")
    an.add_argument("--mock", action="store_true"); an.add_argument("--budget", type=float, default=1.0)
    ia = sub.add_parser("interactions", help="figures about agreement/disagreement and belief spread")
    ia.add_argument("--mock", action="store_true")
    v = sub.add_parser("view"); v.add_argument("--run", required=True)
    args = p.parse_args(argv)

    cfg = load_config()
    user, key = _env()
    if args.cmd in ("run", "estimate") and args.condition not in cfg["conditions"]:
        sys.exit(f"unknown condition '{args.condition}'; options: {', '.join(cfg['conditions'])}")
    if args.cmd == "estimate":
        n_seeds = args.seeds[0] if len(args.seeds) == 1 else len(args.seeds)  # `--seeds 3` = three seeds
        print(est.format_estimate(est.estimate(cfg, args.condition, n_seeds, args.rounds,
                                               key if key and key != PLACEHOLDER_KEY else None)))
    elif args.cmd == "run":
        if not args.mock:
            _real_checks(cfg, args.condition, key)
            e_ = est.estimate(cfg, args.condition, len(args.seeds), args.rounds, key)
            print(est.format_estimate(e_))
            if not args.yes and input("Make real API calls? [y/N] ").strip().lower() != "y":
                sys.exit("Cancelled.")
        asyncio.run(_run(cfg, args, user, key))
    elif args.cmd == "aggregate":
        aggregate.run(cfg, args.mock)
    elif args.cmd == "plot":
        plot.run(cfg, args.mock)
    elif args.cmd == "analyze":
        if not args.no_llm and (not key or key == PLACEHOLDER_KEY):
            sys.exit("SIM_ANTHROPIC_API_KEY is not set (or use --no-llm).")
        analyze.run(cfg, key, args.mock, use_llm=not args.no_llm, budget=args.budget)
    elif args.cmd == "interactions":
        interactions.run(cfg, args.mock)
    elif args.cmd == "view":
        view.render(cfg, args.run)
