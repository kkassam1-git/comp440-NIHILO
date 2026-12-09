"""OWNER: Owen. Label every town message with the LLM judge (see docs/PLAN.md, Phase 1, Owen).

Entry point used by `python -m sim.town analyze`: run(cfg, key, mock=False, use_llm=True, budget=1.0).
Read raw logs from sim.town.runner.town_root(cfg, mock) / "raw" / <user> / *.jsonl.gz.
Write results/town/analysis/messages.csv (one row per message).
"""


def run(cfg, key, mock=False, use_llm=True, budget=1.0):
    raise SystemExit("sim/town/analyze.py is not built yet (owner: Owen, docs/PLAN.md Phase 1).")
