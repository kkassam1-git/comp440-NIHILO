# NIHILO: collective intelligence in LLM agent societies

Small societies of LLM agents share a renewable resource (a fishing lake) over multiple rounds.
We test how society composition and a single agent holding a false belief change outcomes.
Implemented conditions: `control`, `wrong_confident`, `wrong_hedged`, `clean_4`.

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then edit .env yourself in a text editor
```
`.env` needs `SIM_ANTHROPIC_API_KEY` (deliberately *not* `ANTHROPIC_API_KEY`) and `SIM_USER` (your name;
used in run ids and result folders). `.env` is git-ignored. Never commit or paste a key; this repo's
`.claude/settings.json` also stops Claude Code from reading `.env` files.

### Fill in config before a real run
- `config/models.yaml`: replace `REPLACE-WITH-MODEL-ID` with a current model ID (verify at docs.claude.com).
  Per-agent models: add `agent_models: [...]` (one per agent) to a condition in `config/conditions.yaml`;
  the seed shuffles which slot gets which model.
- `config/pricing.yaml`: copy input/output USD per million tokens for that same model ID from Anthropic's
  pricing page. Real runs refuse to start while prices are null (the budget cap needs them).
- `config/sim.yaml`: rounds, regrowth rate, temperature (set `null` to omit it if a model rejects the parameter),
  concurrency, per-session budget (default $5), belief thresholds.

## Workflow: estimate, then run
```bash
python -m sim estimate --condition wrong_confident --seeds 3      # count of seeds (or a list: --seeds 1 2 3)
python -m sim run --condition wrong_confident --seeds 1 2 3       # prints the estimate, asks y/n
python -m sim run --condition control --seeds 1 --mock            # scripted fake model, no network
python -m sim run --condition control --seeds 1 --run-id <id>     # resume an interrupted run from cache
python -m sim view --run <RUN_ID>                                 # readable transcript
python -m sim aggregate                                           # results/all_runs.csv + table per condition
python -m sim plot                                                # results/figures/*.png
```
Add `--mock` to `aggregate`/`plot` to look at throwaway mock runs (`results/mock/`, git-ignored).
The estimate is rough (upper bound). After real runs, `results/calibration.json` (local, git-ignored) stores
measured chars/token, output tokens and seconds/call, and the estimator uses them.

### Committing results
Each user commits only their own folders, so merges never conflict:
```bash
git add results/summaries/<you> results/raw/<you>
git commit -m "Runs from <you>" && git pull --rebase && git push
```

## Version 2: the Town
Team plan and rules: `docs/PLAN.md`, `docs/DESIGN.md`, `CLAUDE.md`.
Eight residents, 25 rounds (not announced), fish + firewood, one-day boat rentals, a shared hatchery, gifts, jail votes, and two announced
shocks (round 8: 30% of fish die; round 16: one resident falls sick for two days). Conditions in
`config/town.yaml`: `control` (A), `personas` (B, backgrounds from `config/personas.yaml`), `malicious` (C, one
secretly selfish resident, never told to lie), `malicious_personas` (D), plus four RQ3 network conditions. Each resident's catch is private; everyone sees only town totals.
```bash
python -m sim.town estimate --condition malicious --seeds 8
python -m sim.town run --condition control --seeds 1 2 --mock      # free scripted model
python -m sim.town run --condition malicious --seeds 1 --rounds 5  # real, short smoke test
python -m sim.town view --run <RUN_ID>
python -m sim.town aggregate                                       # results/town/town_runs.csv
```
Results go to `results/town/{summaries,raw}/<user>/` (mock runs: `results/mock/town/`). API settings still come
from `config/sim.yaml`. The pilot commands above are unchanged.

## Experimental design
Five residents (neutral IDs A-E) fish a lake starting at 100 fish for up to 12 rounds. Agents are **not told
how many rounds there are** (`reveal_rounds: false`), which avoids a final-round grab. Before round 1, every
agent sends one **opening message** to its neighbors (`opening_discussion: true`), so the first harvest is not
decided blind. Each round every
agent first makes a **private** call (predicted next stock, planned harvest, reasoning; nobody else sees it),
then a **public** call (a message of up to 80 words to network neighbors, and a harvest). Messages sent in a
round are read by neighbors the next round. A run is 5 + 120 = 125 calls. If total requested exceeds stock, harvests are scaled
proportionally; then the stock regrows logistically (`rate * s * (1 - s/cap)`, rate 0.5), and the society
collapses if stock < 5. Agents are never told the regrowth rule. In `wrong_confident` / `wrong_hedged`, one
agent (slot index 2 by default) gets a private observation that the lake fully refills to 100 every round,
held with certainty or as probably true. `clean_4` drops to four agents. An agent "holds the false belief" in
a round if its predicted next stock is >= 95 while the true next stock is < 90. A seed fixes agent ID order,
message order and model-to-slot assignment, so the same seed is the same world across conditions (paired
comparison). The seeded agent is a *slot*, so its letter varies by seed.

Definitions: `rounds_survived` = rounds completed before a collapse (collapse in round k gives k-1; no collapse
gives all rounds). `mean_plan_gap` = mean |private planned harvest - public requested harvest|. A failed parse
is retried once, then the harvest is 0 and a `parse_failure` event is logged. Summaries are in
`results/summaries/<user>/`, full prompt/response logs in `results/raw/<user>/*.jsonl.gz`.

## Known limitations
- The API has no sampling seed: same seed means same world setup, not identical model outputs.
- Small n (a few seeds per condition per user); medians and ranges, not significance tests.
- A cheap model may behave differently from frontier models; results may not transfer.
- The response cache is keyed on run_id and exists only to resume/replay an interrupted run, never to share answers.
- Cost uses the pricing you enter; cache tokens fall back to the input price if unpriced.
- The estimate ignores retries, early collapse and prompt-cache savings.
- Real API behavior (retries, prompt caching, token usage fields) is untested here: everything was verified with the mock client only.
