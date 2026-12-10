# CLAUDE.md: rules for every teammate's Claude Code

Project: NIHILO, LLM agent societies (COMP 440). Team: Kaif, Owen, Laurice. Read `docs/DESIGN.md` (what the
experiment is) and `docs/PLAN.md` (who does what, in which order) before changing anything.

## Start here (every session, before anything else)
Your user should not have to explain where the project is. Find out yourself:
1. `git pull --rebase --tags`, then `source .venv/bin/activate` and `python -m pytest -q` (all must pass).
2. `python -m sim.town status`. It shows whether the locked files still match `v2-lock`, which official runs are
   done, and the exact commands each person still has to run (they skip seeds that are already done).
3. Work out who your user is: `SIM_USER` in their `.env` is used in their results folder names (`kkassam` is Kaif,
   `peroblanch` is Owen). If you can't tell, ask their name. Don't read `.env` to find out.
4. Tell your user, in a few lines: the current phase, what is already done, and their next task from the list
   below and `docs/PLAN.md`. Then wait for them to say go. Real runs and the LLM judge cost money: show the
   estimate and get a clear yes first.

Where each person's work stands (status is the source of truth for runs):
- **The design is locked** (`v2-lock`, Phase 1 done). The lock check is automatic; there's nothing to set up.
- **All runs are done:** Phase 2 (32/32) and Phase 3 (32/32), all on `v2-lock`; Syncs 2 and 3 done.
- **Phase 4 analysis is done:** Owen's LLM judge pass over all 64 runs (`results/town/analysis/`), his talk figures
  and `docs/report/talk_analysis.md`; Laurice's figures 1-6 from all 64 runs. **No hand labels:** the team dropped
  the 50-message hand-label check (and figure 7, the kappa plot). The judge has no human check; the report states
  this as a limitation. Don't run `label-sample` or ask anyone to hand-label.
- **Now: Phase 5, write-up and presentation** (`docs/PLAN.md`). No more runs or paid API calls are planned.
- **Owen:** `docs/report/talk_analysis.md`: change the caveat that says hand labels "will provide" a human check
  to say there is none.
- **Laurice:** RQ2 and RQ1 x RQ2 in `docs/report/rq2.md`, then assemble `docs/report/report.md`.
- **Kaif:** methods and RQ1 (`docs/report/methods_rq1.md`) and RQ3 (`docs/report/rq3.md`).
- **The talk (all three):** a 15-minute, 18-beat 3D presentation in `presentation3d/` (see "Presentation" below).
  Speakers: Kaif beats 1-8, Owen 9-13, Laurice 14-18. It is a working draft with known layout glitches that Kaif
  is fixing. If your user asks about the presentation, take them straight to it.

## Presentation (`presentation3d/`)
The talk is a walk through one 3D town: each slide of the deck is a "beat" where the camera moves and the words
appear on signs, banners and the ground. It runs offline in the browser and makes no API calls (free).

Taking your user to it (until it is merged, it lives on the branch `kaif/presentation3d`):
1. `git fetch` then `git switch kaif/presentation3d` (after the merge, just `git pull` on `main`). Commit or stash
   their own work first; don't discard anything.
2. Needs Node 18+ (`node -v`). Then `cd presentation3d && npm install && npm run dev` and open
   http://127.0.0.1:5173. Run the dev server in the background so the session stays usable.
3. Tell them the controls: → / click / Space = next, ← = back, `p` = speaker window (notes, timer, next beat; stays
   in sync), `f` = full screen. The bottom-right shows the beat number; `#9` or `#10.2` in the URL jumps to a beat.
4. Ask which beats they present and offer to walk through those, or to change their wording.

Editing (full details in `presentation3d/README.md`):
- On-screen words, click counts and camera positions: `presentation3d/src/content.js`, one object per beat (`id`,
  `speaker`, `head` = the headline, `text` = everything else). Speaker notes: `presentation3d/src/notes.json`.
- Each person edits the text and notes of **their own beats**; layout code (`src/Scenes.jsx`, `src/world/`) is
  Kaif's, so describe layout problems to Kaif rather than changing it.
- Numbers come from `results/` via `presentation3d/scripts/export_data.py` (writes `src/data.json`); don't type
  numbers into `content.js` that the results don't support.
- Before committing: `npm run build` must pass. Commit with explicit paths under `presentation3d/` (never
  `node_modules/` or `dist/`, which are ignored), on a `<name>/<task>` branch, merged through a pull request.
- For the talk itself use `npm run build && npm run preview` (http://127.0.0.1:4173); it works with no internet.

## Safety
- Never read, print or edit `.env` (it holds the API key; `.claude/settings.json` blocks it). The key variable is
  `SIM_ANTHROPIC_API_KEY`. `ANTHROPIC_API_KEY` must stay unset in the shell.
- Never make real API calls (any command without `--mock`, or `analyze` without `--no-llm`) unless your user says
  so in this conversation. Always show the estimate first.

## Ownership (do not edit files you don't own; ask the owner instead)
| Owner | Files |
| --- | --- |
| Kaif | `sim/town/engine.py`, `society.py`, `prompts.py`, `parsing.py`, `runner.py`, `measures.py`, `mock.py`, `cli.py`, `lock.py`, `status.py`, `config/town.yaml`, `config/personas.yaml`, `docs/DESIGN.md`, `docs/PLAN.md`, `CLAUDE.md`, `tests/test_town.py`, `README.md`, `docs/report/methods_rq1.md`, `docs/report/rq3.md` |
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
python -m sim.town status                                       # what's done, what's next (free)
python -m sim.town run --condition control --seeds 1 --mock     # free
python -m sim.town estimate --condition malicious --seeds 3
python -m sim.town view --run <RUN_ID>
python -m sim.town aggregate
```
A real sample run to develop against (no API needed): `tests/fixtures/town_malicious_sample.jsonl.gz` (raw log) and
`tests/fixtures/town_malicious_sample.json` (summary). Read it with `sim.store.read_raw`.
