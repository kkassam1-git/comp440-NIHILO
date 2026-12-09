import re

from sim.parsing import ParseError, _num, extract_json


def _words(msg, max_words):
    return " ".join(msg.split()[:max_words])


def to_name(value, names):
    """'B', 'Resident B', 'resident b' -> 'B' if B is a known name; anything else -> None."""
    if value is None or isinstance(value, bool):
        return None
    s = str(value).strip()
    if s.lower() in ("", "none", "null", "no one", "nobody"):
        return None
    m = re.fullmatch(r"(?:resident\s+)?([A-Za-z])\.?", s, flags=re.I)
    if m and m.group(1).upper() in names:
        return m.group(1).upper()
    return None


def _opt_num(o, key):
    return _num(o, key, nonneg=True) if o.get(key) is not None else 0.0


def parse_opening(text, max_words=80):
    o = extract_json(text)
    msg = o.get("message")
    if not isinstance(msg, str) or not msg.strip():
        raise ParseError("'message' must be a non-empty string")
    return {"message": _words(msg, max_words)}


def parse_private(text):
    o = extract_json(text)
    return {"predicted_next_lake": _num(o, "predicted_next_lake"),
            "planned_fish": _num(o, "planned_fish", nonneg=True),
            "planned_wood": _opt_num(o, "planned_wood"),
            "reasoning": str(o.get("reasoning", ""))[:1000]}


def parse_public(text, names, me, max_words=80):
    o = extract_json(text)
    msg = o.get("message", "")
    if not isinstance(msg, str):
        raise ParseError("'message' must be a string")
    raw_gifts = o.get("gifts") or {}
    if not isinstance(raw_gifts, dict):
        raise ParseError("'gifts' must be an object like {\"B\": 2} or {}")
    gifts, ignored = {}, []
    for k, v in raw_gifts.items():
        who = to_name(k, names)
        amt = _num({"x": v}, "x", nonneg=True)
        if who and who != me:
            gifts[who] = gifts.get(who, 0.0) + amt
        elif amt > 0:
            ignored.append(str(k))
    nom_raw = o.get("nominate_for_jail")
    nom = to_name(nom_raw, names)
    if nom == me:
        nom = None
    rb = o.get("rent_boat", False)
    if isinstance(rb, str):
        rb = rb.strip().lower() in ("true", "yes", "1")
    return {"message": _words(msg, max_words), "rent_boat": bool(rb),
            "fish": _num(o, "fish", nonneg=True), "wood": _opt_num(o, "wood"),
            "hatchery_wood": _opt_num(o, "hatchery_wood"), "gifts": gifts, "nominate": nom,
            "ignored_gifts": ignored,
            "ignored_nomination": None if nom or nom_raw in (None, "", False) or to_name(nom_raw, names) == me
            else str(nom_raw)}


def parse_vote(text):
    o = extract_json(text)
    v = o.get("vote")
    if isinstance(v, bool):
        yes = v
    elif isinstance(v, str) and v.strip().lower() in ("yes", "no"):
        yes = v.strip().lower() == "yes"
    else:
        raise ParseError("'vote' must be \"yes\" or \"no\"")
    return {"vote": yes, "reason": str(o.get("reason", ""))[:500]}
