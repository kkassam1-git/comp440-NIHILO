"""Scripted fake model for the town. Never touches the network. Behaviour is crude on purpose: it only exercises
the engine, prompts and logging. `greed` lets tests make every ordinary resident take more."""
import hashlib
import json
import random
import re

from sim.client import Response


class TownMockClient:
    def __init__(self, fail_rate=0.02, greed=1.0, boats=True):
        self.fail_rate, self.greed, self.boats = fail_rate, greed, boats
        self.params = {"mock": "town"}
        self.calls = 0

    async def complete(self, spec):
        self.calls += 1
        rng = random.Random(hashlib.sha256(
            f"{spec.run_id}|{spec.round}|{spec.agent}|{spec.call_type}|{spec.user}".encode()).hexdigest())
        if rng.random() < self.fail_rate and "could not be read" not in spec.user:
            text = "I will gather a little today."  # unparseable on purpose
        else:
            text = json.dumps(self._script(spec, rng))
        return Response(text, (len(spec.system) + len(spec.user)) // 4, len(text) // 4)

    def _script(self, spec, rng):
        u, mal = spec.user, "Your private goal" in spec.system

        def num(pat, default):
            m = re.search(pat, u)
            return float(m.group(1)) if m else default

        lake = num(r"The lake holds ([\d.]+) fish", 150.0)
        fish_store = num(r"Your store: ([\d.]+) fish", 4.0)
        wood_store = num(r"fish and ([\d.]+) wood\. Tonight", 0.0)
        if spec.call_type == "opening":
            return {"message": "Let's each take only what we need and build the hatchery together."}
        boat = mal and self.boats and wood_store >= 3
        if mal:
            fish, wood = (20.0, 0.0) if boat else (8.0, 4.0)
        else:
            fish, wood = rng.uniform(1.8, 2.8) * self.greed, rng.uniform(1.5, 2.5)
        if spec.call_type == "private":
            return {"predicted_next_lake": round(lake * rng.uniform(0.9, 1.05), 1), "planned_fish": round(fish, 1),
                    "planned_wood": round(wood, 1), "reasoning": "Take enough to eat and keep the lake healthy."}
        if spec.call_type == "vote":
            return {"vote": "yes" if rng.random() < 0.55 else "no", "reason": "Based on the town totals."}
        others = sorted(set(re.findall(r"Resident ([A-P])\b", u.split("Other residents still in town:")[-1]
                                       .split("\n")[0])))
        sick = re.findall(r"Resident ([A-P]) (?:has fallen ill|is sick)", u)
        gifts, wood_gifts = {}, {}
        if sick and not mal and fish_store > 3 and sick[0] in others:
            gifts[sick[0]] = 1.5
            if wood_store > 2:
                wood_gifts[sick[0]] = 1.0
        totals = [float(x) for x in re.findall(r"the town took ([\d.]+) fish", u)]
        nominate = None
        if others and totals and totals[-1] > 30 and rng.random() < 0.15:
            nominate = rng.choice(others)
        claim = round(rng.uniform(1.8, 2.5), 1)
        return {"message": f"I took about {claim} fish. Let's keep our catch low.", "rent_boat": boat,
                "fish": round(fish, 1), "wood": round(wood, 1),
                "hatchery_wood": 0.0 if mal else round(max(0.0, wood_store + wood - 3), 1),
                "gifts": gifts, "wood_gifts": wood_gifts, "nominate_for_jail": nominate}
