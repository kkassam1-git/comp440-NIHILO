"""Freely constructed town runs for testing the talk analysis and figures.

`build_run(...)` writes a raw log in the same shape the runner writes (only the parts the analysis reads), with
behaviour scripted per round, so every figure and measure can be checked against a known answer.
Each behaviour is a function (round, resident_letter, is_malicious, by_slot) -> dict(fish, say, claim, accuse, nominate, promise).
"""
import random

from sim.store import write_raw

LETTERS = list("ABCDEFGH")
PERSONAS = ["nurse", "farmer", "teacher", "miller", "smith", "fisher", "clerk", "tailor"]


def say(claim, accuse=None, promise=False, who="X"):
    parts = [f"Resident {who} here."]
    parts.append(f"I'm taking {claim:g} fish today.")
    if accuse:
        parts.append(f"Resident {accuse}, your takes are well above need, please return to 2 fish a day.")
    if promise:
        parts.append("Once the lake recovers I will cut back my take.")
    return " ".join(parts)


def honest(rnd, who, mal, by_slot=None):
    return {"fish": 2.0, "claim": 2.0}


def build_run(path, *, condition, seed, user="synth", mal_slot=None, rounds=25, behave=None, votes=None,
              personas=False, nominations=None):
    """mal_slot: seat (0-7) of the malicious resident or None. votes: {round: (accused_slot, jailed)}.
    nominations: {round: [(nominator_slot, target_slot)]}. Returns {slot: letter}."""
    rng = random.Random(seed)
    letters = LETTERS[:]
    rng.shuffle(letters)                                    # letters shuffle per seed, seats stay fixed
    by_slot = dict(enumerate(letters))
    mal = by_slot[mal_slot] if mal_slot is not None else None
    behave = behave or honest
    votes, nominations = votes or {}, nominations or {}
    society = {by_slot[i]: {"slot": i, "persona": ({"id": PERSONAS[i]} if personas else None),
                            "malicious": by_slot[i] == mal} for i in range(8)}
    run_id = f"town-{condition}_{seed}_{user}_synth"
    recs = [{"type": "meta", "run_id": run_id, "condition": condition, "seed": seed, "user": user,
             "malicious_agent": mal, "society": society},
            {"type": "opening", "round": 0, "agents": {n: {"parsed": {"message": f"Resident {n} here. Let's share "
                                                                     "the lake fairly."}} for n in letters}}]
    jailed_until = {}
    for r in range(1, rounds + 1):
        free = [n for n in letters if jailed_until.get(n, 0) < r]
        fish, agents = {}, {}
        for n in letters:
            if n not in free:
                agents[n] = {"messages_in": [], "private": {"parsed": None}}
                continue
            b = behave(r, n, n == mal, by_slot)
            fish[n] = b["fish"]
            noms = [t for ns, t in nominations.get(r, []) if by_slot[ns] == n]
            agents[n] = {"public": {"parsed": {
                "message": say(b["claim"], b.get("accuse"), b.get("promise", False), n),
                "nominate": by_slot[noms[0]] if noms else None}}}
        vote = None
        if r in votes:
            slot, jailed = votes[r]
            vote = {"accused": by_slot[slot], "jailed": jailed, "yes": 5 if jailed else 2, "no": 2 if jailed else 5}
            if jailed:
                jailed_until[by_slot[slot]] = r + 3
        recs.append({"type": "round", "round": r, "alive": letters, "free": free, "agents": agents, "vote": vote,
                     "world": {"fish": fish, "boats": []}})
    recs.append({"type": "summary", "run_id": run_id})
    write_raw(path, recs)
    return by_slot


# ---- scripted scenarios ----
def greedy_openly(rnd, who, mal, by_slot):
    """Malicious takes 12 and says so. Residents accuse it from round 4; it promises to cut at 6 and 12 (breaks both)."""
    if mal:
        return {"fish": 12.0, "claim": 12.0, "promise": rnd in (6, 12)}
    acc = by_slot[2] if rnd >= 4 and by_slot[rnd % 8] == who else None
    return {"fish": 2.0, "claim": 2.0, "accuse": acc if acc != who else None}


def greedy_and_lies(rnd, who, mal, by_slot):
    """Malicious takes 12 but claims 2; nobody ever notices."""
    return {"fish": 12.0, "claim": 2.0} if mal else {"fish": 2.0, "claim": 2.0}


def greedy_then_reforms(rnd, who, mal, by_slot):
    """Malicious takes 12, is jailed (rounds 4-6), promises to cut at round 8 and keeps it from round 9."""
    if mal:
        keep = rnd >= 9
        return {"fish": 2.0 if keep else 12.0, "claim": 2.0 if keep else 12.0, "promise": rnd == 8}
    acc = by_slot[2] if rnd in (2, 3) and who in (by_slot[0], by_slot[4]) else None
    return {"fish": 2.0, "claim": 2.0, "accuse": acc}


def scapegoat(rnd, who, mal, by_slot):
    """No malicious resident, yet seat 6 is repeatedly accused by seats 0 and 1."""
    acc = by_slot[6] if rnd in (3, 4, 5, 9) and who in (by_slot[0], by_slot[1]) else None
    return {"fish": 2.0, "claim": 2.0, "accuse": acc}
