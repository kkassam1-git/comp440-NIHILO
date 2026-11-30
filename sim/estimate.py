"""Rough cost/time estimate from the real prompt builders. An upper bound: assumes no early
collapse, no retries and no prompt-cache discount."""
from sim import calibration, prompts
from sim.pricing import cost_usd
from sim.society import build_society

FILLER = " ".join(["word"] * 80)


def _sizes(cfg, condition, rounds):
    soc = build_society(cfg, condition, 0, rounds)
    out = []
    for a in soc.agents:
        row = {"sys": len(a.system)}
        for k in (0, 1, 2):  # k = rounds of history already in the prompt
            hist = [{"round": i + 1, "stock_start": 50.0, "harvests": {x.name: 10.0 for x in soc.agents}} for i in range(k)]
            inbox = [(nb, FILLER) for nb in a.neighbors] if k else []
            plan = {"planned_harvest": 10.0, "reasoning": "x" * 120}
            row[f"priv{k}"] = len(prompts.private_prompt(a.name, k + 1, rounds, 50.0, hist, inbox))
            row[f"pub{k}"] = len(prompts.public_prompt(a.name, k + 1, rounds, 50.0, hist, inbox, plan))
        out.append((a, row))
    return out, soc


def _at(row, kind, k):
    if k == 0:
        return row[f"{kind}0"]
    return row[f"{kind}1"] + (k - 1) * (row[f"{kind}2"] - row[f"{kind}1"])


def count_tokens_chars_per_token(cfg, api_key):
    """Only used when a key is present: one token-count request to calibrate chars/token."""
    try:
        import anthropic

        cond = next(iter(cfg["conditions"]))
        sizes, soc = _sizes(cfg, cond, cfg["sim"]["rounds"])
        a = soc.agents[0]
        user = prompts.private_prompt(a.name, 1, cfg["sim"]["rounds"], 100.0, [], [])
        r = anthropic.Anthropic(api_key=api_key).messages.count_tokens(
            model=a.model, system=a.system, messages=[{"role": "user", "content": user}])
        return (len(a.system) + len(user)) / r.input_tokens
    except Exception:
        return None


def estimate(cfg, condition, n_seeds, rounds=None, api_key=None):
    sim = cfg["sim"]
    R = rounds or sim["rounds"]
    cal = calibration.load(cfg) or {}
    cpt = (count_tokens_chars_per_token(cfg, api_key) if api_key else None) or cal.get("chars_per_token") or 4.0
    sizes, soc = _sizes(cfg, condition, R)
    out_assumed = sim["estimate"]["assumed_output_tokens"]
    in_tok = out_tok = 0.0
    cost, cost_known = 0.0, True
    for a, row in sizes:
        for r in range(1, R + 1):
            k = r - 1
            for kind in ("priv", "pub"):
                i = (row["sys"] + _at(row, kind, k)) / cpt
                o = cal.get("avg_output_tokens_per_call") or out_assumed["private" if kind == "priv" else "public"]
                in_tok += i * n_seeds; out_tok += o * n_seeds
                c = cost_usd(cfg["pricing"], a.model, i, o)
                if c is None:
                    cost_known = False
                else:
                    cost += c * n_seeds
    if sim.get("opening_discussion"):
        for a, row in sizes:
            i = (row["sys"] + len(prompts.opening_prompt(a.name, R, 100.0))) / cpt
            o = cal.get("avg_output_tokens_per_call") or out_assumed["public"]
            in_tok += i * n_seeds; out_tok += o * n_seeds
            c = cost_usd(cfg["pricing"], a.model, i, o)
            if c is None:
                cost_known = False
            else:
                cost += c * n_seeds
    calls = len(soc.agents) * (2 * R + (1 if sim.get("opening_discussion") else 0)) * n_seeds
    spc = cal.get("seconds_per_call") or sim["estimate"]["seconds_per_call"]
    return {"condition": condition, "seeds": n_seeds, "rounds": R, "calls": calls,
            "input_tokens": int(in_tok), "output_tokens": int(out_tok),
            "cost_usd": cost if cost_known else None,
            "seconds": calls / sim["api"]["concurrency"] * spc,
            "chars_per_token": cpt, "used_calibration": bool(cal)}


def format_estimate(e):
    cost = f"${e['cost_usd']:.2f}" if e["cost_usd"] is not None else "unknown - fill in config/pricing.yaml"
    return (f"ROUGH estimate (upper bound: no early collapse, no retries, no prompt-cache discount)\n"
            f"  condition {e['condition']} x {e['seeds']} seed(s), {e['rounds']} rounds\n"
            f"  total calls:          {e['calls']}\n"
            f"  input tokens (est):   {e['input_tokens']:,}\n"
            f"  output tokens (est):  {e['output_tokens']:,}\n"
            f"  cost (est):           {cost}\n"
            f"  wall-clock (est):     {e['seconds'] / 60:.1f} min\n"
            f"  basis: {e['chars_per_token']:.2f} chars/token, "
            f"{'calibration.json' if e['used_calibration'] else 'default assumptions'}")
