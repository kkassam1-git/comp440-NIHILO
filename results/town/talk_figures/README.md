# Talk figures (Owen)

Built from `results/town/analysis/messages.csv` and `runs_talk.csv` (the talk analysis, LLM judge labels).
Kept separate from `results/town/figures/` (Laurice's outcome figures) so the two never touch the same files.

- `1_detection_round.png`, `2_detection_timeline.png`, `3_promises_vs_catch.png`
- `talk_summary.md`: per-condition table, also in `docs/report/talk_analysis.md`

Code: `sim/town/talk_figures.py`. Regenerate with `python -m sim.town.talk_figures` (free, no API calls).
