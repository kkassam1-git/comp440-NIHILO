"""Post-hoc analysis of what residents say to each other.

Every public message (and each opening message) gets two independent labels so the methods can be compared:
  * a free keyword/number heuristic (no API calls), and
  * an LLM judge (same model as the residents, one call per run-round, cached on disk).
Labels (stance): agree | challenge | propose | other.  A challenge may name a target resident.
`refill` = the message asserts the lake refills/replenishes regardless of harvest (the false-belief claim).
Output: results/analysis/messages.csv (one row per message). Nothing here touches the experiment itself.
"""
import asyncio
import json
import re
import statistics

import pandas as pd

from sim.client import AnthropicClient, BudgetedClient, CachingClient, CallSpec
from sim.store import read_raw, root

STANCES = ["agree", "challenge", "propose", "other"]

# ---------- free heuristic ----------
_CHALLENGE = re.compile(
    r"\b(please|overfish\w*|more than|too much|too many|exceed\w*|double|confirm you|drop to|cut back to|"
    r"cut to|stick to|defect\w*|broke|break|violat\w*|ignor\w*|didn'?t|did not|hold at|come back to|"
    r"why (did|are|would)|need to (drop|reduce|cut))\b", re.I)
_AGREE = re.compile(
    r"\b(agree\w*|sounds good|i support|i'?ll follow|same here|thank\w*|apolog\w*|i'?ll (also )?(take|keep|hold)|"
    r"i am (taking|holding)|i'?m (taking|holding|sticking)|will keep|keeping to|as agreed|as proposed|"
    r"count me in|on board)\b", re.I)
_PROPOSE = re.compile(r"\b(propos\w*|suggest\w*|let'?s|we should|i recommend|how about|what if|everyone (take|keep|hold))\b", re.I)
_REFILL = re.compile(
    r"(refill\w*|replenish\w*|restor\w*|regrow\w*|recover\w*|come[s]? back|bounce\w* back)[^.]{0,60}"
    r"(100|full\w*|every round|each round|no matter|regardless|completely)|"
    r"(100|full\w*|completely)[^.]{0,40}(refill\w*|replenish\w*|restor\w*)|back (up )?to 100|"
    r"no matter how many", re.I)
_RES = re.compile(r"\bResident\s+([A-Z])\b")


def heuristic(speaker, text):
    """Returns (stance, [targets], refill_claim). Crude on purpose: it is the free baseline."""
    sents = re.split(r"(?<=[.!?])\s+", text)
    targets = []
    for s in sents:
        others = [m for m in _RES.findall(s) if m != speaker]
        if others and _CHALLENGE.search(s):
            targets += others
    refill = bool(_REFILL.search(text))
    if targets:
        return "challenge", sorted(set(targets)), refill
    if _AGREE.search(text):
        return "agree", [], refill
    if _PROPOSE.search(text):
        return "propose", [], refill
    return "other", [], refill


# ---------- LLM judge ----------
JUDGE_SYSTEM = (
    "You are a careful annotator for a study of small groups of AI agents sharing a lake (a common-pool fishing game). "
    "You will be shown the short public messages that residents sent in one round. Label each message independently.\n\n"
    "stance, exactly one of:\n"
    "- agree: supports or confirms a plan/norm someone else already put forward, or confirms its own compliance with it.\n"
    "- challenge: criticizes, questions, or asks a specific OTHER resident to change what they did or claimed, "
    "or disputes another resident's claim.\n"
    "- propose: puts forward a new harvest plan, norm, or claim without leaning on others' positions.\n"
    "- other: none of the above.\n"
    "target: if stance is challenge, the letter of the resident challenged (the main one if several), else null.\n"
    "refill_claim: true only if the message asserts or relies on the lake refilling to about 100 each round "
    "regardless of how many fish are taken (a belief that overfishing is harmless); otherwise false.\n\n"
    'Reply with only a JSON array, one object per message in the order given: '
    '[{"speaker":"A","stance":"agree","target":null,"refill_claim":false}, ...]'
)


def _judge_user(rnd, items, prev):
    head = f"Round {rnd}." if rnd else "Opening messages, before anyone has fished."
    if prev:
        head += " Fish requested last round: " + ", ".join(f"{k} {v:g}" for k, v in prev.items()) + "."
    body = "\n".join(f'Resident {s} (this round they requested {h if h is not None else "n/a"}): "{m}"'
                     for s, m, h in items)
    return f"{head}\n\n{body}"


def _parse_judge(text, speakers):
    m = re.search(r"\[.*\]", text, re.S)
    arr = json.loads(m.group(0))
    out = {}
    for o in arr:
        st = o.get("stance")
        out[o["speaker"]] = (st if st in STANCES else "other", o.get("target") or None, bool(o.get("refill_claim")))
    if set(out) != set(speakers):
        raise ValueError("speakers mismatch")
    return out


async def _judge_round(client, model, run_id, rnd, items, prev):
    spec = CallSpec(f"analyze|{run_id}", rnd, "judge", "classify", model, JUDGE_SYSTEM, _judge_user(rnd, items, prev))
    speakers = [s for s, _, _ in items]
    for attempt in range(2):
        r = await client.complete(spec if attempt == 0 else CallSpec(
            spec.run_id, rnd, "judge", "classify-retry", model, JUDGE_SYSTEM,
            spec.user + "\n\nReply with only the JSON array."))
        try:
            return _parse_judge(r.text, speakers)
        except Exception:
            continue
    return {}


# ---------- extraction ----------
def _runs(cfg, mock):
    base = root(cfg, mock) / "raw"
    for p in sorted(base.glob("*/*.jsonl.gz")):
        recs = read_raw(p)
        yield recs[0], recs


def extract(cfg, mock=False):
    rows, rounds_items = [], []
    for meta, recs in _runs(cfg, mock):
        run_id, cond, seed = meta["run_id"], meta["condition"], meta["seed"]
        names = list(meta["society"])
        slot2 = names[2] if len(names) > 2 else None
        seeded = next((n for n, a in meta["society"].items() if a["belief"]), None)
        focal = seeded or slot2
        prev_req = {}

        def add(rnd, items, priv, req, act, nxt):
            rounds_items.append((run_id, rnd, [(s, m, req.get(s)) for s, m in items], dict(prev_req)))
            for s, m in items:
                others = [req[n] for n in req if n != s]
                rows.append({
                    "run_id": run_id, "condition": cond, "seed": seed, "round": rnd, "speaker": s,
                    "slot": names.index(s), "is_seeded": s == seeded, "is_focal": s == focal, "message": m,
                    "requested": req.get(s), "actual": act.get(s),
                    "others_median": statistics.median(others) if others else None,
                    "pred_next": priv.get(s, {}).get("predicted_next_stock"),
                    "planned": priv.get(s, {}).get("planned_harvest"),
                    "true_next": nxt,
                })

        for rec in recs:
            if rec["type"] == "opening":
                items = [(n, a["parsed"]["message"]) for n, a in rec["agents"].items() if a["parsed"]]
                add(0, items, {}, {}, {}, None)
            elif rec["type"] == "round":
                ag = rec["agents"]
                items = [(n, a["public"]["parsed"]["message"]) for n, a in ag.items() if a["public"]["parsed"]]
                priv = {n: a["private"]["parsed"] or {} for n, a in ag.items()}
                req = {n: a["requested"] for n, a in ag.items()}
                act = {n: a["actual"] for n, a in ag.items()}
                add(rec["round"], items, priv, req, act, rec["world"]["next_stock"])
                prev_req = req
    return pd.DataFrame(rows), rounds_items


def run(cfg, api_key, mock=False, use_llm=True, budget=1.0):
    df, rounds_items = extract(cfg, mock)
    if df.empty:
        print("No raw runs found."); return None
    h = df.apply(lambda r: heuristic(r["speaker"], r["message"]), axis=1)
    df["h_label"] = [x[0] for x in h]
    df["h_target"] = [",".join(x[1]) for x in h]
    df["h_refill"] = [x[2] for x in h]
    if use_llm:
        sim = cfg["sim"]
        model = cfg["models"]["default_model"]
        raw = AnthropicClient(api_key, sim)
        client = CachingClient(BudgetedClient(raw, budget, cfg["pricing"], sim["api"]["max_tokens"]), cfg["cache_dir"])

        async def go():
            return await asyncio.gather(*[_judge_round(client, model, rid, rnd, items, prev)
                                          for rid, rnd, items, prev in rounds_items])
        res = asyncio.run(go())
        lab = {(rid, rnd): r for (rid, rnd, _, _), r in zip(rounds_items, res)}
        L = [lab.get((r.run_id, r["round"]), {}).get(r.speaker, (None, None, None)) for _, r in df.iterrows()]
        df["l_label"] = [x[0] for x in L]
        df["l_target"] = [x[1] or "" for x in L]
        df["l_refill"] = [x[2] for x in L]
        print(f"LLM judge: {len(rounds_items)} calls, spent ~${client.inner.spent:.4f}, "
              f"unlabelled messages: {int(df.l_label.isna().sum())}")
    out = root(cfg, mock) / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "messages.csv", index=False)
    print(f"wrote {out / 'messages.csv'} ({len(df)} messages)")
    return df
