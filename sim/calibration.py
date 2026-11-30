import json
from pathlib import Path


def path(cfg):
    return Path(cfg["results_dir"]) / "calibration.json"


def load(cfg):
    p = path(cfg)
    return json.loads(p.read_text()) if p.exists() else None


def update(cfg, summaries):
    """Fold real (non-mock) runs into running totals: tokens, cost, seconds, chars."""
    cal = load(cfg) or {"calls": 0, "seconds": 0.0, "prompt_chars": 0, "input_tokens": 0,
                        "output_tokens": 0, "cost_usd": 0.0}
    for s in summaries:
        ci = s["calibration_inputs"]
        cal["calls"] += ci["uncached_calls"]; cal["seconds"] += ci["call_seconds"]
        cal["prompt_chars"] += ci["prompt_chars"]; cal["input_tokens"] += ci["input_tokens"]
        cal["output_tokens"] += ci["output_tokens"]; cal["cost_usd"] += s["cost_usd"] or 0.0
    if cal["calls"]:
        cal["seconds_per_call"] = cal["seconds"] / cal["calls"]
        cal["avg_output_tokens_per_call"] = cal["output_tokens"] / cal["calls"]
    if cal["input_tokens"]:
        cal["chars_per_token"] = cal["prompt_chars"] / cal["input_tokens"]
    p = path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cal, indent=2))
    return cal
