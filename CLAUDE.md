# CLAUDE.md: rules for every teammate's Claude Code

Project: NIHILO, LLM agent societies (COMP 440). Team: Kaif, Owen, Laurice. Read `docs/DESIGN.md` (what the
experiment is) and `docs/PLAN.md` (who does what, in which order) before changing anything.

## Safety
- Never read, print or edit `.env` (it holds the API key; `.claude/settings.json` blocks it). The key variable is
  `SIM_ANTHROPIC_API_KEY`. `ANTHROPIC_API_KEY` must stay unset in the shell.
- Never make real API calls (any command without `--mock`, or `analyze` without `--no-llm`) unless your user says
  so in this conversation. Always show the estimate first.

## Ownership (do not edit files you don't own; ask the owner instead)
| Owner | Files |
| --- | --- |
| Kaif | `sim/town/engine.py`, `society.py`, `prompts.py`, `parsing.py`, `runner.py`, `measures.py`, `mock.py`, `cli.py`, `lock.py`, `config/town.yaml`, `config/personas.yaml`, `docs/DESIGN.md`, `docs/PLAN.md`, `CLAUDE.md`, `tests/test_town.py`, `README.md`, `docs/report/methods_rq1.md`, `docs/report/rq3.md` |
| Owen | `sim/town/analyze.py`, `sim/town/talk_figures.py`, `tests/test_town_analyze.py`, `tests/test_town_talk_figures.py`, `tests/town_synth.py`, `results/town/talk_figures/`, `results/town/analysis/messages.csv`, `results/town/analysis/runs_talk.csv`, `docs/report/talk_analysis.md` |
| Laurice | `sim/town/figures.py`, `sim/town/labels.py`, `tests/test_town_figures.py`, `results/town/figures/`, `results/town/analysis/hand_labels.csv`, `docs/report/rq2.md`, `docs/report/report.md` |
| Each person | only their own `results/town/summaries/<SIM_USER>/` and `results/town/raw/<SIM_USER>/` |

The pilot (`sim/*.py` outside `sim/town/`, `config/sim.yaml` except via Kaif, `tests/test_sim.py`) is frozen.
Shared helpers you may import but not edit: `sim/client.py`, `sim/parsing.py`, `sim/store.py`, `sim/pricing.py`.

## Git
- Code work happens on a branch named `<name>/<task>` (e.g. `owen/town-analysis`), pushed and merged to `main`
  through a pull request after `python -m pytest -q` passes.
- Results (run folders) go straight to `main`: `git add results/town/summaries/<you> results/town/raw/<you>`,
  commit, `git pull --rebase`, `git push`. Never `git add -A` or `git add .`.
- Always `git pull --rebase` before you push. Never force-push `main`.
- After the `v2-lock` tag exists, nobody changes the locked files: `config/town.yaml`, `config/personas.yaml`,
  `config/sim.yaml`, `config/models.yaml` and everything the runner imports (the full list is `LOCKED_PATHS` in
  `sim/town/lock.py`). A change to them means a new tag and rerunning everything. Results commits and analysis,
  figure and doc changes are fine, so `main` moving past the tag is expected.
- `python -m sim.town run` (without `--mock` or `--smoke`) checks this itself: it refuses to start if any locked
  file differs from `v2-lock`, including uncommitted edits, or if `--rounds` is given. `aggregate` re-checks the
  commit every run recorded. Never work around these checks; if one fails, stop and tell Kaif.

## Useful commands
```bash
source .venv/bin/activate
python -m pytest -q
python -m sim.town run --condition control --seeds 1 --mock     # free
python -m sim.town estimate --condition malicious --seeds 3
python -m sim.town view --run <RUN_ID>
python -m sim.town aggregate
```
A real sample run to develop against (no API needed): `tests/fixtures/town_malicious_sample.jsonl.gz` (raw log) and
`tests/fixtures/town_malicious_sample.json` (summary). Read it with `sim.store.read_raw`.
