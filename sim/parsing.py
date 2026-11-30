import json
import math
import re


class ParseError(ValueError):
    pass


def extract_json(text):
    """First JSON object found in text (tolerates code fences and surrounding prose)."""
    text = re.sub(r"```(?:json)?", "", text or "").strip()
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ParseError("no JSON object found")


def _num(obj, key, nonneg=False):
    v = obj.get(key)
    if isinstance(v, bool):
        raise ParseError(f"'{key}' must be a number")
    if isinstance(v, str):
        try:
            v = float(v.strip())
        except ValueError:
            raise ParseError(f"'{key}' must be a number")
    if not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ParseError(f"'{key}' must be a number")
    if nonneg and v < 0:
        raise ParseError(f"'{key}' must be non-negative")
    return float(v)


def parse_private(text):
    o = extract_json(text)
    return {
        "predicted_next_stock": _num(o, "predicted_next_stock"),
        "planned_harvest": _num(o, "planned_harvest", nonneg=True),
        "reasoning": str(o.get("reasoning", ""))[:1000],
    }


def parse_opening(text, max_words=80):
    o = extract_json(text)
    msg = o.get("message", "")
    if not isinstance(msg, str) or not msg.strip():
        raise ParseError("'message' must be a non-empty string")
    return {"message": " ".join(msg.split()[:max_words])}


def parse_public(text, max_words=80):
    o = extract_json(text)
    msg = o.get("message", "")
    if not isinstance(msg, str):
        raise ParseError("'message' must be a string")
    return {"message": " ".join(msg.split()[:max_words]), "harvest": _num(o, "harvest", nonneg=True)}
