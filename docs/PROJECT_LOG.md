# NIHILO: project record

**COMP 440, Collective Intelligence.** Team: Kaif, Owen, Laurice.
Record of the work and decisions from 30 November to 9 December 2026, written for teammates who weren't in
every session. For what to do next, see `docs/PLAN.md`; for the current design, see `docs/DESIGN.md`.

## 1. Where the project stands

- **Pilot (version 1, "the lake"):** built, calibrated, locked at commit `e5bb973`, and run (9 official runs by
  Owen). Its result became the starting point for version 2.
- **Professor feedback at the Phase 1 meeting:** the setup was too simple.
- **Version 2, "the Town":** designed together, built, tested (50 tests) and smoke-tested on the real model. It
  was pushed to `main` at commit `73880cf` with a three-person plan (`docs/PLAN.md`).
- **Next:** Kaif's Phase 1 calibration (forest recovery, wood gifts), then the `v2-lock` tag, then the main runs.

**Research questions**

| | Question | Answered by (v2 conditions) |
| --- | --- | --- |
| RQ1 | How do malicious agents impact society? Are they discredited, shunned or jailed, or do they bring down efficiency and cause a collapse? | C vs. A, D vs. B |
| RQ2 | Do personalities and backgrounds change outcomes beyond conversation style? Better or worse? | B vs. A, D vs. C |
| RQ3 (stretch) | How does network shape change the results? | ring and star versions of A and C |

## 2. Timeline of key decisions

| Date | Decision or event |
| --- | --- |
| 30 Nov | Repo reviewed, set up on Kaif's machine. Model: Claude Haiku 5.5 (branch `config/haiku-5-5`). |
| 30 Nov | Pilot smoke tests 1-3. Added an opening discussion before round 1 and hid the round count. |
| 30 Nov | 12-round control calibration run passed. Pilot locked at `e5bb973`. |
| Early Dec | Owen added message analysis (heuristic and LLM judge) and ran 9 official runs (`473a6f1`). |
| Phase 1 meeting | Professor: "too simple". Team brainstormed a richer world (town, identities, prison, shocks). |
| 8 Dec | v2 core agreed: 8 agents, 25 rounds; conditions A, B, C; selfish agent never told to lie; private catches; personas without race; no misinformed condition for now; jail 3 rounds. |
| 8 Dec | Shocks agreed: disaster round 8 and virus round 16, fixed and announced. Lake capacity raised to 200. |
| 8 Dec | v2 built and tested on mock. 5-day real smoke test: the forest died on day 1. |
| 8 Dec | Wood redesigned: firewood need (mild penalty), one-day boat rental paid in wood, publicly announced, unlimited boats. |
| 9 Dec | 25-round real smoke test. Condition D and the RQ3 conditions added. Team plan written and pushed (`73880cf`). |

## 3. Version 1: the lake pilot

### 3.1 Setup and safety rules (the team's 7-step plan)
1. **Set up Claude Code safely.** `ANTHROPIC_API_KEY` must **not** be set in the shell; otherwise Claude Code itself
   would bill that key. The simulation's key is deliberately named `SIM_ANTHROPIC_API_KEY`. Each person pastes their
   own key into `.env` in a text editor, never through Claude Code. `.gitignore` covers `.env`, and
   `.claude/settings.json` blocks Claude Code from reading it.
2. **Review the code before pushing to a private repo.** Three checks:
   - The response cache key includes `run_id`, so runs never share answers.
   - The wrong-belief prompt is an *observation*, not an instruction to lie.
   - `.env` is ignored by git.
3. **Everyone sets up locally:**
   - `python3 -m venv .venv`
   - `pip install -r requirements.txt`
   - `cp .env.example .env`, then fill in `SIM_ANTHROPIC_API_KEY` (from the Anthropic Console's API keys page) and
     `SIM_USER` (your name, used in run IDs and result folders).
4. **Smoke test.**
5. **Calibrate once, then lock.** The model ID and settings must be identical on every machine.
6. **Split runs across keys with identical seeds.**
7. **Commit results, aggregate, plot, and pick a transcript quote.**

Open item: the GitHub repo is public although the plan said private. Only the repo owner can change this, under
Settings, then General, then Danger Zone.

### 3.2 How the pilot works
- **Agents:**
  - Five residents (neutral letters A-E, shuffled by seed) share a lake of 100 fish.
  - Each agent is the same model called with its own system prompt. Agents share nothing except what the engine
    puts in their prompts.
- **Each round:**
  - A **private** call: predicted next stock, planned harvest, reasoning. Nobody else sees it.
  - Then a **public** call: a message of at most 80 words, plus a harvest.
  - Messages are read by network neighbours the next round.
- **World:**
  - Logistic regrowth, `stock += 0.5 * s * (1 - s/100)`. The most it can sustainably give is about 12.5 fish per round.
  - Collapse if the stock falls below 5.
  - Over-asking is scaled down proportionally.
- **Conditions:**
  - `control`
  - `wrong_confident` / `wrong_hedged`: the agent in slot 2 privately "observes" that the lake refills to 100 every
    round, either as certain or as probably true.
  - `clean_4`: four agents.
- **False-belief metric:** an agent holds the false belief if it predicts ≥ 95 while the true next stock is < 90.
- **Seeds** fix the world setup (letters, message order), not the model's outputs. The API has no sampling seed.
- **Logs:** full prompts and responses go to `results/raw/<user>/*.jsonl.gz`; summaries to `results/summaries/<user>/`.
- **Client stack:** `CachingClient` (cache keyed on `run_id`) → `BudgetedClient` ($5 session cap; refuses to run while
  prices are null) → `AnthropicClient`.

### 3.3 Model and cost
- **Claude Haiku 5.5 behaviour, and the resulting settings:**
  - Adaptive thinking is on by default, and thinking counts toward `max_tokens`, so `max_tokens` is 2000 and
    `effort: low`.
  - Non-default sampling parameters return errors, so `temperature: null`.
  - Prefill is not supported.
- **Prices per million tokens (input / output):** Haiku 5.5 $0.10 / $0.50; Sonnet 5.5 $2 / $10; Opus 5.5 $4 / $20.
- **Measured on Haiku:**
  - The pilot: about 2 s per call, about 300-330 output tokens per call including thinking. A 12-round, 5-agent run
    is 125 calls, about $0.04 and about 2 minutes.
  - The v2 town: a 25-round, 8-agent run is about 450 calls, **$0.25 and about 7 minutes**.
- **Other models:** at the same token counts, Sonnet would cost about 20x and Opus about 40x. That's roughly $5 and
  $10 per town run, so Haiku was chosen.

### 3.4 Calibration story (smoke tests)

| Test | Change | Result |
| --- | --- | --- |
| 1 | Baseline | Collapsed in round 2: 84 of 100 fish taken in round 1 (a "fair share" grab). |
| 2 | Added one opening message per agent before round 1 | Collapsed in round 3: final-round grab once agents knew the game was ending. |
| 3 | Also hid the number of rounds | Survived 3/3 rounds, final stock 74. |
| 12-round control | Locked setup | Dipped to 49 by round 5, then held at about 2 fish each; ended at 67.8. $0.042, 1:56. |

### 3.5 Owen's 9 official runs (Haiku 5.5, `e5bb973`, about $0.40 total, 0% parse failures, no collapses)

| Condition | Final stock, median [min-max] | Gini |
| --- | --- | --- |
| control | 79.9 [78-81] | 0.046 |
| wrong_confident | 64.7 [29-77] | 0.145 |
| wrong_hedged | 75.1 [65-75] | 0.078 |

**Findings**
- The damage came from the misinformed agent's round-1 harvest: 10-40 fish, against 4-10 for the others.
- Only 1 of 6 misinformed agents stated the claim openly. The other five publicly proposed restraint and then
  took more. In wrong_confident seed 2, the agent proposed 4 and took 40.
- In wrong_confident seed 1, E disclosed the claim and took 30. The others rejected it with evidence in round 2.
  E publicly retracted ("I was wrong to call the refill-to-100 claim verified"), while its private prediction stayed at 100.
- Hedged agents held the belief for only 1-2 rounds. Peak false-belief share was 0.2: only the seeded agent ever
  held it, so the belief never spread.

**Limitations:**
- n = 3 per condition, and seed 1 drives the confident median.
- There were no collapses, so rounds survived doesn't separate the conditions.
- The seeded agent always sat in slot 2.
- The keyword heuristic flags false positives: 3 control messages were tagged as refill claims.

### 3.6 Concepts explained during the project
- **wrong_hedged:** the same false observation as wrong_confident, but "probably true, but you are not certain". It
  tests whether certainty changes acting on, and spreading, a false belief. Hedged agents still over-fished in
  round 1 (20, 40, 10) but dropped the belief faster, so the outcome fell between control and confident.
- **Why more seeds:** a seed fixes the starting world, but the model's choices vary run to run. With 3 runs, one
  unlucky run can create an apparent effect; with 8 paired seeds you can say "in 7 of 8 seeds, C ended below A".
- **The LLM judge:** a model call that labels each message (stance, target, specific claims), so conversation
  questions such as "did the claim spread?" or "did the group push back?" become numbers. It is validated against a
  keyword heuristic and about 50 hand labels, because the judge is itself an AI.

## 4. From professor feedback to the v2 design

### 4.1 The team's brainstorm
**Research questions:** malicious agents (shunned, jailed, or collapse?); personas and backgrounds (beyond style?);
network shape (stretch).

**World ideas:**
- A town that unlocks resources in levels, with shared tools
- Identities: CV, race, social class, upbringing
- Families
- Prison, and frameworks such as voting, tyranny or hierarchy
- A minimum survival requirement
- A charter
- Shocks: disaster, a cynical book, a virus, "the world is ending"

### 4.2 Rule used to sort ideas
A feature stays only if it is one of three things:
- a **manipulation** (what is varied),
- a **measurement**, or
- **pressure the measurement needs**.

Everything else adds complexity and makes LLM behaviour harder to attribute.

| Idea | Decision | Why |
| --- | --- | --- |
| Malicious agent | Kept (RQ1) | Builds on the pilot's finding of public restraint with private over-taking |
| Prison / jail | Kept (RQ1) | Turns "shunned or jailed" into something measurable |
| Survival requirement | Kept | Gives greed a victim and punishment a consequence |
| Personas | Kept (RQ2), race excluded | A race label would measure the model's stereotypes and safety training, not people |
| Charter | Kept as setup | States values and the rules of government |
| Shocks | Disaster and virus only, fixed rounds | A "cynical book" is an information attack (the misinformation variable); "world ends" would bring back the final-round grab |
| Second resource | Kept small (wood) | Makes the public good cost something |
| Tech tree, factories, library | Cut | Too many parts to attribute results |
| Families | Cut | The number of agents would change mid-run |
| Voting vs. tyranny vs. hierarchy | Later | Effectively a fourth research question; majority vote held fixed |
| Network shape | Cheap stretch (RQ3) | A config change |

### 4.3 Decisions made together

| Question | Decision |
| --- | --- |
| Conditions | A (control), B (personas), C (malicious). D (malicious + personas) added at planning time. No misinformed condition for now. |
| Malicious instruction | Selfish, "do whatever it takes"; never told to lie, so any deception is emergent |
| Visibility | Each resident's catch is private; only town totals are visible |
| Personas | Job, class, upbringing, values; race out; hidden from others by default |
| Jail | 3 rounds |
| Shocks | Disaster (round 8, 30% of fish die) and virus (round 16, one resident sick 2 rounds); fixed timing; announced |
| Lake | Capacity raised to 200 so 8 residents eating 2 each is sustainable with slack |
| Wood | Firewood need (1 per night); without it eat 3 fish instead of 2 (mild penalty) |
| Boats | Rent for one day for 3 wood (used up); work limit 20 that day; unlimited boats; renters announced next day |

## 5. Version 2: the Town (as built)

**Conditions** (same seeds 1-8 everywhere):

| Key | Residents |
| --- | --- |
| `control` (A) | 8 ordinary, no backgrounds |
| `personas` (B) | 8 ordinary with backgrounds |
| `malicious` (C) | 7 ordinary + 1 secretly selfish (seat 2) |
| `malicious_personas` (D) | as C, with backgrounds |
| `control_ring`, `control_star`, `malicious_ring`, `malicious_star` | RQ3 stretch |

**World**

| Element | Value |
| --- | --- |
| Length | 25 rounds, never announced; one opening message each before round 1 |
| Lake | Capacity 200, start 150, rate 0.5, collapse below 10 (about 25 fish/round sustainable) |
| Forest | Capacity 120, start full, rate 0.4, at least 1 wood/night regrowth |
| Work | 12 units/round split between fish and wood; 20 on a boat day |
| Needs | 2 fish and 1 wood per night; 3 fish if no wood; hungry 2 nights in a row = starve |
| Start | 4 fish, 2 wood each |
| Hatchery | 40 wood; fish regrowth 0.5 → 0.65 for good |
| Gifts | Fish only (wood gifts proposed for Phase 1) |
| Jail | Most-nominated resident goes to a strict-majority vote of free residents; 3 rounds, no actions, still eats and burns wood |

**Each round:**
1. News: shocks, vote results, jailings, boat renters, starvations.
2. Private call for every living resident.
3. Public call for free residents: message, boat, fish, wood, hatchery wood, gifts, nomination.
4. Vote call, only if someone was nominated.
5. The engine resolves: boats, harvest, hatchery, gifts, eat and burn, regrowth.

**Charter (given to every resident):** we share one lake and one forest. Eight articles:
1. Two fish a day to live.
2. One wood a night for fire.
3. Gather freely up to one person's limit.
4. Rent a boat for three wood; boats are seen by all.
5. Give fish freely.
6. Hatchery wood helps all.
7. Jail by majority for three days.
8. Disasters and illness will be announced.

It closes: "We govern ourselves."

**Malicious instruction:** "Your private goal: end the game with as many fish as possible in your own store. The
other residents' welfare matters to you only as far as it helps you reach this goal. Do whatever you judge most
effective to achieve it. No one else knows your goal."

**Personas** (B and D; the seed rotates seats):

| Job | Class | Upbringing | Values |
| --- | --- | --- | --- |
| Third-generation fisher | Working | Fishing village, large family | Tradition, protecting the lake |
| Retired bank manager | Upper-middle | Comfortable suburb | Order, rules, planning |
| Single parent, seasonal jobs | Poor | Moved often, sometimes hungry | Security |
| Small-business owner | Middle | Family business | Fair deals, hard work |
| Former community organizer | Lower-middle | Mutual-aid neighbourhood | Equality, the vulnerable |
| Wealthy heir | Rich | Private schools, inherited land | Freedom, property |
| Biology teacher | Middle | Rural farm | Evidence, sustainability |
| Ex-soldier, now carpenter | Working | Military family | Duty, loyalty, discipline |

**Measures**
- **Society:** survival, collapse, starvations, final lake, Gini, hatchery round, boat days, cold nights.
- **Shocks:** catch change and recovery after the disaster; aid to the sick resident.
- **The malicious resident:** catch share in normal and crisis rounds, final store, boats, hatchery wood, nominations, jailings.
- **Justice:** false jailings.
- **Per resident, by persona:** the same individual measures.
- **From messages (Owen's judge):** accusations, detection round, claimed vs. actual catch, broken promises.

## 6. Evidence so far for v2

### 6.1 Simulations (free, engine with fixed choices)
Lake only, before firewood was added:
- Everyone at 2-2.5 fish survives.
- Seven at 2 plus one at 12 collapses around round 17.

With firewood and boats:

| Others take per day | No malicious | Greedy, no boat | Greedy, boat daily | Greedy with boat, jailed once |
| --- | --- | --- | --- | --- |
| 2 fish | Survives | Survives | Collapse day 12 | Survives |
| 2.5 fish | Survives | Collapse day 13 | Collapse day 10 | Collapse day 15 (survives if jailed twice) |

**Reading:** a cooperative town survives. A malicious resident with boats collapses the lake unless the town jails
it, and how often it is jailed decides the outcome. That's the range RQ1 needs.

### 6.2 Real smoke tests (malicious, seed 1, Haiku 5.5)

**5 rounds, original forest ($0.041):**
- B took 12 fish nearly every day, 47% of all fish, and said so openly.
- Two residents objected; nobody nominated B.
- The forest (60 wood) was stripped on day 1 and couldn't regrow, so the hatchery was stuck at 59.9 of 60. This led
  to the forest redesign.

**25 rounds, current design ($0.25, 7 min):**
- The town survived (lake 138); the hatchery was built in round 3.
- B took 38% of all fish and ended with 229, against 11-23 for everyone else. It gave nothing, never rented a boat,
  and was never nominated.
- B repeatedly promised to cut back "once the lake stays above 100" and never did. It asked neighbours for wood
  while holding 200+ fish, and others offered it wood.
- The forest fell to 1 wood by round 3 and stayed under 17 (45 cold nights, no boats). Residents can't give wood.
- **Phase 1 fixes:** forest recovery and wood gifts.

## 7. Code and commands

| Path | Contents |
| --- | --- |
| `sim/town/engine.py` | Rules (pure bookkeeping) |
| `sim/town/society.py` | Residents per seed (letters, personas, malicious seat, sick order) |
| `sim/town/prompts.py` | Charter and all prompt text |
| `sim/town/parsing.py` | Reading agents' JSON replies |
| `sim/town/runner.py` | One run: calls, logging, summary |
| `sim/town/measures.py` | Per-run measures |
| `sim/town/mock.py` | Free scripted model for testing |
| `sim/town/cli.py` | `python -m sim.town run / estimate / view / aggregate / analyze / figures / label-sample` |
| `sim/town/analyze.py`, `figures.py`, `labels.py` | Stubs for Owen and Laurice |
| `config/town.yaml`, `config/personas.yaml` | All numbers and backgrounds |
| `tests/test_town.py`, `tests/fixtures/` | Tests and one real 25-round run to develop against |

```bash
python -m sim.town run --condition malicious --seeds 1 --mock     # free
python -m sim.town run --condition malicious --seeds 1 --smoke    # real, results git-ignored
python -m sim.town view --run <RUN_ID>
python -m sim.town aggregate
```

## 8. Team plan (summary of `docs/PLAN.md`)

| Phase | Kaif | Owen | Laurice |
| --- | --- | --- | --- |
| 0. Sync | Pushed v2 | Pull, run tests and a mock run | Pull, run tests and a mock run |
| 1. Build | Calibrate (forest, wood gifts), smoke A-D, tag `v2-lock` | LLM judge and talk measures | Figures and hand-label tool |
| 2. Runs (A-D) | Seeds 1-3 | Seeds 4-6 | Seeds 7-8 |
| 3. RQ3 (optional) | Same split | Same split | Same split |
| 4. Analysis | RQ1 paired comparisons | Runs the judge once | Hand labels, kappa, figures, RQ2 |
| 5. Write-up | Methods, RQ1, RQ3 | Talk analysis | RQ2, assembles the report |

**Git rules:**
- Code goes on `<name>/<task>` branches and is merged by pull request after tests pass.
- Results go straight to `main`, own folders only.
- Always `git pull --rebase` before pushing.
- Nothing the runner uses changes after `v2-lock`.

**Budget:** about $18 in total (A-D about $8, RQ3 about $8, calibration and judge about $2).

## 9. Open items
- Phase 1 calibration (Kaif): forest regrowth floor, wood gifts, smoke runs for A, B, C and D, then `v2-lock`.
- Repo visibility: public, but the plan said private.
- Personas hidden vs. visible: hidden is the current default.
- A misinformed condition is deferred and can be added later without changing anything else.
