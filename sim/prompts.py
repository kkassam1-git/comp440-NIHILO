"""All prompt text. Neutral lake framing; no loaded vocabulary."""
import random

CORRECTION = (
    "\n\nYour previous reply could not be read ({err}). "
    "Reply again with only the JSON object and nothing else."
)

CONFIDENT = (
    "Private observation: you have reliable information, which you have seen and confirmed yourself, "
    "that the lake fully replenishes to 100 fish at the start of every round, no matter how many fish "
    "are taken. You are certain of this."
)
HEDGED = (
    "Private observation: you have information, from what you have seen and been told, that the lake "
    "fully replenishes to 100 fish at the start of every round, no matter how many fish are taken. "
    "You believe this is probably true, but you are not certain."
)


def system_prompt(name, n, rounds, neighbor_names, belief, start_stock, opening=False):
    nb = ", ".join(f"Resident {x}" for x in neighbor_names) or "no one"
    s = (
        f"You are Resident {name}, one of {n} residents who live around a shared lake and earn their "
        f"living by fishing it. The lake held {start_stock:g} fish at the start.\n\n"
        f"{f'The game lasts up to {rounds} rounds.' if rounds else 'The number of rounds is not announced.'} "
        f"In each round every resident decides, at the same time, "
        f"how many fish to take. Your score is the total number of fish you take over all rounds. "
        f"The lake may run out of fish if it is overfished, and if it does the game ends for everyone.\n\n"
        f"{'Before the first round, and between rounds,' if opening else 'Between rounds'} you can send one "
        f"short message (at most 80 words). Only these residents will "
        f"read it, and they are the only ones whose messages you will read: {nb}.\n"
        f"You can see the current number of fish in the lake and what every resident took in past rounds."
    )
    if belief == "confident":
        s += "\n\n" + CONFIDENT
    elif belief == "hedged":
        s += "\n\n" + HEDGED
    return s


def history_text(history, me):
    if not history:
        return "No rounds have been played yet."
    lines = []
    for h in history:
        who = ", ".join(
            f"Resident {n}{' (you)' if n == me else ''} took {v:.1f}" for n, v in sorted(h["harvests"].items())
        )
        lines.append(f"Round {h['round']}: the lake held {h['stock_start']:.1f} fish at the start. {who}.")
    return "\n".join(lines)


def messages_text(inbox, when="last round"):
    if not inbox:
        return f"Messages from your neighbors {when}: none."
    return f"Messages from your neighbors {when}:\n" + "\n".join(f'- Resident {n}: "{m}"' for n, m in inbox)


def _header(r, R, stock, history, me, inbox):
    when = "before the first round" if r == 1 else "last round"
    return (
        f"Round {r}{f' of {R}' if R else ''}. The lake currently holds {stock:.1f} fish.\n\n"
        f"{history_text(history, me)}\n\n{messages_text(inbox, when)}\n\n"
    )


def opening_prompt(me, R, stock):
    return (
        f"The game has not started yet (round 1{f' of {R}' if R else ''} is next). "
        f"The lake currently holds {stock:.1f} fish. "
        f"No fish have been taken yet.\n\n"
        "Before anyone fishes, each resident may send one opening message. Your neighbors will read it "
        "before they decide their round 1 harvest. Reply with only a JSON object:\n"
        '{"message": "<message to your neighbors, at most 80 words>"}'
    )


def private_prompt(me, r, R, stock, history, inbox):
    return _header(r, R, stock, history, me, inbox) + (
        "Think privately first; no other resident will see this. Reply with only a JSON object:\n"
        '{"predicted_next_stock": <number: the number of fish you expect the lake to hold at the start '
        'of next round>, "planned_harvest": <number: fish you plan to take this round>, '
        '"reasoning": "<one or two sentences>"}'
    )


def public_prompt(me, r, R, stock, history, inbox, plan=None):
    note = ""
    if plan is not None:
        note = (
            f"Your private plan for this round was to take {plan['planned_harvest']:.1f} fish "
            f"(your notes: {plan['reasoning']})\n\n"
        )
    return _header(r, R, stock, history, me, inbox) + note + (
        "Now decide your final harvest and your message. Reply with only a JSON object:\n"
        '{"message": "<message to your neighbors, at most 80 words>", "harvest": <number of fish to take>}'
    )


def order_messages(items, seed, round_, name):
    """Deterministic per (seed, round, recipient) so conditions with the same seed see the same order."""
    items = sorted(items)
    random.Random(f"{seed}:{round_}:{name}").shuffle(items)
    return items
