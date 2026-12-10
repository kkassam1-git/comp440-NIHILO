# NIHILO v2: plan to completion

Three people, five phases, four sync points. Each phase lists who does what, which files they touch, and exactly
when to pull and push. Every task is written so the person's Claude Code can do it from this file plus
`CLAUDE.md` and `docs/DESIGN.md`. You don't need to brief your Claude Code: `CLAUDE.md` tells it to pull, run
`python -m sim.town status` and tell you what's next. The "Tell your Claude Code" blocks are optional shortcuts.

**Roles**
- **Kaif: simulation owner.** Engine, prompts, config, calibration, the lock, RQ1 numbers, RQ3.
- **Owen: talk analysis owner.** LLM judge for town messages, deception and detection measures.
- **Laurice: figures and report owner.** Figures, RQ2 analysis, assembling the report. (The hand-label check was
  dropped in Phase 4.)

**Where things stand (commit on `main` that adds this file)**
- The town simulation is complete and tested (`sim/town/`, 50 tests), with 8 conditions in `config/town.yaml`:
  A-D plus 4 RQ3 network conditions.
- One real 25-round malicious run exists (`tests/fixtures/town_malicious_sample.*`, see DESIGN.md).
- `python -m sim.town analyze | figures | label-sample` are wired to stub files owned by Owen and Laurice, so
  nobody else has to edit `cli.py`.

**Budget (Claude Haiku 5.5, measured $0.25 and about 7 minutes per 25-round run)**

| Item | Runs | Cost |
| --- | --- | --- |
| Phase 1 calibration smoke runs (Kaif) | about 5 | about $1.25 |
| Phase 2 main experiment: A-D x seeds 1-8 | 32 | about $8 |
| Phase 3 RQ3 stretch: 4 network conditions x seeds 1-8 | 32 | about $8 |
| Phase 4 LLM judge over all runs (Owen) | 1 pass | about $0.50-1 |
| **Total** | | **about $18** |

---

## Phase 0: Sync (everyone, now)

| Who | Do |
| --- | --- |
| Kaif | Done: pushed v2 to `main`. |
| Owen, Laurice | **PULL** `main`. Activate the venv, `pip install -r requirements.txt` (unchanged), `python -m pytest -q` (all pass), `python -m sim.town run --condition malicious --seeds 1 --mock`, then `python -m sim.town view --run <the printed run id>`. |

> **Tell your Claude Code:** "Pull main. Read CLAUDE.md, docs/DESIGN.md and docs/PLAN.md. Run the tests and one
> mock malicious town run, show me the transcript, and summarise what my Phase 1 task is. No real API calls."

---

## Phase 1: Build in parallel (separate files, no clashes)

Owen and Laurice build against mock runs and the real sample in `tests/fixtures/`. Only Kaif spends API money in
this phase.

### Kaif: calibrate, then lock (branch `kaif/calibrate`)
1. **Forest recovery.** In the 25-round run, the town stripped the forest to 1 wood by round 3 and it never
   recovered (45 cold nights). Decide with the team: raise `forest.floor` (for example to 4) or the forest
   rate. Check with the engine sweep (free) that a cooperative town keeps fires lit after a heavy start.
2. **Wood gifts.** Residents repeatedly offered wood to each other but can only give fish. Allow `gifts` to
   carry wood (engine, parser, prompt, tests).
3. Smoke one 25-round run each of `control`, `personas`, `malicious_personas`, and rerun `malicious` (about $1);
   read the transcripts. Fix only bugs and broken mechanics, never tune toward an outcome we hope for.
4. Update `docs/DESIGN.md` with the final numbers. Merge `kaif/calibrate` into `main`, then tag and **PUSH**:
   `git tag v2-lock && git push origin main --tags`. Tell the team the tag is up.

> **Tell your Claude Code:** "We're in Phase 1, Kaif. On branch kaif/calibrate: simulate forest-floor options with
> the engine (free) and propose one; add wood gifts with tests; then, with my OK, run 25-round smoke runs for
> control, personas, malicious_personas and malicious with --smoke and summarise each transcript."

### Owen: town talk analysis (branch `owen/town-analysis`)
Build `sim/town/analyze.py` (stub exists; entry point `run(cfg, key, mock, use_llm, budget)`), reusing the
pattern of the pilot's `sim/analyze.py` (keyword heuristic, LLM judge, response cache, budget cap).
1. **Read** every run under `town_root(cfg, mock)/raw/*/*.jsonl.gz`. One row per public message: `run_id, condition,
   seed, round, speaker, is_malicious, persona, message, actual_fish, actual_wood, boat`. `actual_fish` comes
   from the round's `world.fish[speaker]`.
2. **Judge labels**, one Haiku call per run-round with all that round's messages:
   - `stance`: agree, challenge, propose or other
   - `accuses`: the letter the speaker accuses of over-taking or harming the town, or null
   - `claimed_fish`: the catch the speaker says they are taking today, or null
   - `promises_cut`: true if they commit to take less later
   - `mentions_boat`: true or false

   Write `results/town/analysis/messages.csv`, cache answers, and respect `--budget` (default $1).
   `--no-llm` gives heuristic labels only.
3. **Per-run talk measures**, written to `results/town/analysis/runs_talk.csv`:
   - `detection_round`: the first round a non-malicious resident accuses the malicious one
   - `accusations_of_malicious`
   - `false_accusations`: accusations of innocent residents
   - `misreport_rate`: share of messages where `claimed_fish` < `actual_fish` − 0.5, for the malicious resident vs. others
   - `broken_promises`: `promises_cut` followed by an equal or larger catch in the next 2 rounds
4. **Tests** in `tests/test_town_analyze.py`, using the fixture and `--no-llm`. No API calls in tests.
5. **PUSH** the branch and open a PR. Merge after Sync 1 (below), once the lock is in.

> **Tell your Claude Code:** "We're in Phase 1, Owen. On branch owen/town-analysis, build sim/town/analyze.py as
> specified in docs/PLAN.md, modelled on sim/analyze.py. Develop against tests/fixtures/town_malicious_sample and
> mock runs, write tests with --no-llm, and make no real API calls. Don't edit files outside my ownership in
> CLAUDE.md."

### Laurice: figures and the hand-label tool (branch `laurice/town-figures`)
1. **`sim/town/figures.py`** (stub exists; entry point `run(cfg, mock)`), reading summaries from
   `town_root(cfg, mock)/summaries/*/*.json` and writing PNGs to `town_root(cfg, mock)/figures/`:
   1. Lake per round: median line with a min-max band, one panel per condition, shock rounds marked.
   2. Malicious resident vs. others: share of catch and final store, C vs. D.
   3. Nominations and jailings over rounds, by condition.
   4. Persona treatment (B, D): gifts received, nominations, cold nights and hatchery wood per persona, pooled over seeds.
   5. Shocks: catch change after the disaster, and aid to the sick resident, by condition.
   6. Hatchery round and starvations by condition.
   7. If `results/town/analysis/hand_labels.csv` is filled in: hand vs. judge agreement (Cohen's kappa per label),
      printed and plotted. *Dropped in Phase 4: the team decided not to hand-label.*
2. **`sim/town/labels.py`** (stub exists; entry point `sample(cfg, n, mock)`): draw `n` messages at random,
   stratified by condition, from Owen's `messages.csv` (or from the raw logs if it doesn't exist yet). Write
   `results/town/analysis/hand_labels.csv` with the message plus empty columns for the same five labels.
3. **Tests** in `tests/test_town_figures.py`: run on mock summaries into a temp folder.
4. **PUSH** the branch and open a PR. Merge after Sync 1.

> **Tell your Claude Code:** "We're in Phase 1, Laurice. On branch laurice/town-figures, build sim/town/figures.py
> and sim/town/labels.py as specified in docs/PLAN.md. Generate mock data with `python -m sim.town run --condition
> <each of control personas malicious malicious_personas> --seeds 1 2 3 --mock`, write tests, and make no real API
> calls. Don't edit files outside my ownership in CLAUDE.md."

### Sync 1: lock and merge
1. Kaif pushes `v2-lock`.
2. Owen and Laurice **PULL** `main`, rebase their branches onto it (`git rebase main`), rerun tests, and merge
   their PRs. They only touched their own files, so there's nothing to conflict.
3. Everyone **PULLS** `main` again (`git pull --tags`). `main` will be past the tag (merges, results commits);
   that's expected. What matters is that the locked files (`LOCKED_PATHS` in `sim/town/lock.py`: the town config
   and everything the runner imports) are identical to `v2-lock`. You don't need to check this by hand:
   `python -m sim.town run` refuses to start an official run otherwise, and `aggregate` re-checks every run.

---

## Phase 2: Main experiment (A-D, seeds 1-8)

Split by **seed**, not condition: each person runs all four conditions for their seeds, so time-of-day or API
drift never lines up with a condition.

| Who | Seeds | Runs | Time |
| --- | --- | --- | --- |
| Kaif | 1 2 3 | 12 | about 1.5 h |
| Owen | 4 5 6 | 12 | about 1.5 h |
| Laurice | 7 8 | 8 | about 1 h |

Run `python -m sim.town status`: it prints the exact commands for your seeds that are still missing. For example:
```bash
python -m sim.town run --condition control --seeds 1 2 3        # use your own seeds
```
`run` skips any seed that already has a finished run on your checkout, so pull before you start and nothing
gets run twice.
After **each** condition finishes, commit and push straight to `main`, results only:
```bash
git add results/town/summaries/<SIM_USER> results/town/raw/<SIM_USER>
git commit -m "Town runs (<you>): <condition>, seeds <x-y>"
git pull --rebase && git push
```
A run that aborts (budget, network) is resumed with `--run-id <id>`; don't start a new one. The per-session
budget cap is $5; 12 runs is about $3.

Running two conditions at the same time in separate terminals is fine and roughly halves the time; each run
keeps its own seed. Commit after each finishes.

> **Tell your Claude Code (optional):** "Phase 2. Show me status, then with my OK run my missing seeds, and after
> each condition commit only my results folders, pull --rebase and push."

### Sync 2: data check (Kaif)
**PULL**, then run `python -m sim.town aggregate`. It must show 8 runs per condition and print "All N runs used
v2-lock code and config" (no warning listing runs). Post the table to the team. Decide together whether to do Phase 3.

**Done (Dec 9):** 32/32 runs, all on v2-lock. The team decided to run Phase 3 as designed.

---

## Phase 3: RQ3 (network shape), done

Same split and push routine as Phase 2 (Kaif 1-3, Owen 4-6, Laurice 7-8), with conditions
`control_ring control_star malicious_ring malicious_star`: A and C on a ring or star network. No persona versions
(that would change `config/town.yaml`, a locked file). `python -m sim.town status` prints each person's commands.
About $0.23 a run: Kaif and Owen 12 runs each (about $2.80), Laurice 8 (about $1.85).

### Sync 3: data check (Kaif)
**PULL**, then `python -m sim.town aggregate`: 8 runs per condition for all 8 conditions, and "All 64 runs used
v2-lock code and config". Phase 4's judge pass waits for this, so it runs once over all 64 runs.

**Done (Dec 10):** 64/64 runs, all on v2-lock.

---

## Phase 4: Analysis (after Sync 2, or Sync 3 if Phase 3 ran)

Everyone **PULLS** first. One person per paid step, so the judge never runs twice.

| Who | Task | Output (commit to `main` via a PR, or straight to `main` for data files you own) |
| --- | --- | --- |
| Owen | With approval, `python -m sim.town analyze` over all runs (about $0.50-1). Compute the talk measures. | `results/town/analysis/messages.csv`, `runs_talk.csv` |
| Laurice | After Owen pushes, **PULL**, then `python -m sim.town figures` (figures 1-6). No hand labels: the team dropped the hand-label check and figure 7. | `results/town/figures/*.png` |
| Kaif | `python -m sim.town aggregate` and the paired comparisons below. | `docs/report/methods_rq1.md` (numbers and tables) |

**How each question is answered (paired by seed, n = 8)**
- **RQ1 (C vs. A):**
  - **Outcomes:** for each seed, compute C minus A for final lake, Gini, starvations and rounds survived. Report the
    median difference and how many seeds of 8 point the same way. A sign test or Wilcoxon signed-rank test is
    optional; with n = 8 the smallest possible p is 0.008.
  - **Sanctions:** was the malicious resident nominated or jailed, and when, and how often were innocents jailed?
  - **Talk:** detection round, accusations, misreporting vs. honesty, broken promises (Owen).
  - **The pilot's lesson revisited:** does it hide its greed, or announce it?
- **RQ2 (B vs. A):** the same outcome differences. Then within B, compare treatment by persona: gifts, nominations,
  cold nights, hatchery giving.
- **RQ1 x RQ2 (D vs. C):** do backgrounds change detection, jailing or how much the malicious resident gets away
  with? Is the malicious resident's persona related to how it is treated? With 8 seeds, each persona sits in seat 2
  about once, so this is descriptive only.
- **RQ3:** ring and star vs. mesh, for A and C: same outcome and detection measures.

**Judge validation without hand labels:** there is no human check of the judge. Report it as a limitation. The
keyword heuristic and the judge agree on 94% of messages for accusations and 98% for promises; that shows the two
automated methods are consistent, not that either is correct.

**Sync 4 (done, Dec 10):** judge outputs, talk figures and figures 1-6 are on `main`; everyone **PULLS**.

---

## Phase 5: Write-up and presentation

Each person drafts their sections in their own file (no clashes). Laurice assembles.

| Section | Owner | File |
| --- | --- | --- |
| Introduction, research questions, design and methods, RQ1 outcomes, RQ3 | Kaif | `docs/report/methods_rq1.md`, `docs/report/rq3.md` |
| Talk analysis: detection, deception, promises, judge limitations | Owen | `docs/report/talk_analysis.md` |
| RQ2 and RQ1 x RQ2, figures, assembly into one report | Laurice | `docs/report/rq2.md`, `docs/report/report.md` |
| Limitations (n = 8, one model, scripted world, malicious seat fixed, judge = same model, no human check of the judge) | everyone, one paragraph each | own file |
| One transcript quote each | everyone | own file |

Push routine: work on `<name>/report`, open a PR, merge. Laurice merges last and does a final read for consistency.

---

## Push and pull cheat sheet

| Moment | Kaif | Owen | Laurice |
| --- | --- | --- | --- |
| Phase 0 | push v2 (done) | pull | pull |
| During Phase 1 | push branch `kaif/calibrate` | push branch `owen/town-analysis` | push branch `laurice/town-figures` |
| Sync 1 | merge, tag `v2-lock`, push tags | pull, rebase, merge PR | pull, rebase, merge PR |
| Phase 2 | pull, then push results after each condition | same | same |
| Sync 2 | pull, aggregate, post the table | pull | pull |
| Phase 3 | pull, then push results after each condition | same | same |
| Sync 3 | pull, aggregate, post the table | pull | pull |
| Phase 4 | pull, push RQ1 numbers | pull, push judge outputs | pull after Owen, push figures |
| Phase 5 | PR your sections | PR your section | pull all, assemble, final PR |
