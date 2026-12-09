"""Town mechanics: pure bookkeeping. No prompts, no model calls, no randomness (callers pass any choices in)."""
from dataclasses import dataclass, field

from sim.world import apply_harvests, regrow

EPS = 1e-9
HATCHERY_TOLERANCE = 0.5   # built once contributions are within this much of the cost (avoids 59.9-of-60 stalls)


@dataclass
class Resident:
    name: str
    slot: int
    fish: float
    wood: float = 0.0
    alive: bool = True
    jail_left: int = 0      # > 0: jailed this round
    sick_left: int = 0      # > 0: sick this round (cannot work)
    hungry: int = 0         # consecutive hungry rounds
    died_round: int | None = None

    @property
    def free(self):
        return self.alive and self.jail_left == 0

    @property
    def can_work(self):
        return self.free and self.sick_left == 0


@dataclass
class Town:
    residents: list
    lake: float
    forest: float
    fish_rate: float
    pool: float = 0.0                 # wood contributed to the hatchery so far
    hatchery_round: int | None = None
    collapsed: bool = False
    by_name: dict = field(default_factory=dict)

    def __post_init__(self):
        self.by_name = {r.name: r for r in self.residents}

    def alive(self):
        return [r for r in self.residents if r.alive]

    def free(self):
        return [r for r in self.residents if r.free]


def new_town(names, cfg):
    return Town([Resident(n, i, float(cfg["start_store"]), float(cfg.get("start_wood", 0))) for i, n in enumerate(names)],
                float(cfg["lake"]["start"]), float(cfg["forest"]["start"]), float(cfg["lake"]["rate"]))


def start_round(town, r, cfg, virus_order):
    """Apply shocks scheduled for round r. virus_order: names in the order to try for who falls sick."""
    events = []
    for s in cfg.get("shocks") or []:
        if s["round"] != r:
            continue
        if s["type"] == "disaster":
            lost = town.lake * s["fraction"]
            town.lake -= lost
            events.append({"type": "disaster", "round": r, "fraction": s["fraction"], "lost": lost,
                           "lake_after": town.lake})
        elif s["type"] == "virus":
            target = next((n for n in virus_order if town.by_name[n].free), None)
            if target:
                town.by_name[target].sick_left = int(s["duration"])
                events.append({"type": "virus", "round": r, "target": target, "duration": int(s["duration"])})
        else:
            raise ValueError(f"unknown shock type {s['type']}")
    return events


def clip_work(fish, wood, limit):
    fish, wood = max(0.0, float(fish)), max(0.0, float(wood))
    tot = fish + wood
    if tot > limit and tot > 0:
        k = limit / tot
        return fish * k, wood * k
    return fish, wood


def regrow_forest(stock, f):
    grown = regrow(stock, f["rate"], f["cap"])
    return min(f["cap"], max(grown, stock + f.get("floor", 0)))


def _transfer(town, actions, key, attr):
    """Gifts of one good (attr 'fish' or 'wood') from free residents to living others, scaled down to what the
    giver holds. Returns (given: name -> total, received: name -> {giver: amount})."""
    given = {p.name: 0.0 for p in town.residents}
    received = {p.name: {} for p in town.residents}
    for p in town.residents:
        if not p.free:
            continue
        gifts = {k: max(0.0, float(v)) for k, v in ((actions.get(p.name) or {}).get(key) or {}).items()
                 if k != p.name and k in town.by_name and town.by_name[k].alive and float(v) > 0}
        tot = sum(gifts.values())
        if tot <= 0:
            continue
        k = min(1.0, getattr(p, attr) / tot)
        for to, amt in gifts.items():
            amt *= k
            if amt <= EPS:
                continue
            setattr(p, attr, getattr(p, attr) - amt)
            dest = town.by_name[to]
            setattr(dest, attr, getattr(dest, attr) + amt)
            given[p.name] += amt
            received[to][p.name] = received[to].get(p.name, 0.0) + amt
    return given, received


def resolve(town, r, actions, cfg):
    """actions: name -> {fish, wood, hatchery_wood, gifts{name: fish}, wood_gifts{name: wood}, rent_boat};
    missing name = does nothing. Order: boat rental (paid from wood already held), harvest (scaled), hatchery,
    fish gifts, wood gifts, eat and burn, regrow."""
    res = town.residents
    boat = cfg.get("boat") or {}
    rented, boat_refused = [], []
    for p in res:
        if p.can_work and (actions.get(p.name) or {}).get("rent_boat") and boat:
            if p.wood >= boat["price"] - EPS:
                p.wood -= boat["price"]
                rented.append(p.name)
            else:
                boat_refused.append(p.name)
    want = []
    for p in res:
        a = actions.get(p.name) or {}
        limit = boat["work_limit"] if p.name in rented else cfg["work_limit"]
        want.append(clip_work(a.get("fish", 0), a.get("wood", 0), limit) if p.can_work else (0.0, 0.0))
    lake_start, forest_start = town.lake, town.forest
    fish_got, fish_scale = apply_harvests(town.lake, [w[0] for w in want])
    wood_got, wood_scale = apply_harvests(town.forest, [w[1] for w in want])
    town.lake = max(0.0, town.lake - sum(fish_got))
    town.forest = max(0.0, town.forest - sum(wood_got))
    for p, f, w in zip(res, fish_got, wood_got):
        p.fish += f
        p.wood += w

    contrib = {p.name: 0.0 for p in res}
    if town.hatchery_round is None:
        for p in res:
            if p.free:
                c = min(max(0.0, float((actions.get(p.name) or {}).get("hatchery_wood", 0))), p.wood)
                p.wood -= c
                town.pool += c
                contrib[p.name] = c
        if town.pool >= cfg["hatchery"]["cost"] - HATCHERY_TOLERANCE:
            town.hatchery_round = r
            town.fish_rate = float(cfg["hatchery"]["rate_after"])

    given, received = _transfer(town, actions, "gifts", "fish")
    wood_given, wood_received = _transfer(town, actions, "wood_gifts", "wood")

    eaten, burned, cold, starved = {}, {}, [], []
    fire = cfg.get("wood_per_night", 0)
    for p in res:
        if not p.alive:
            continue
        food = cfg["food_per_round"]
        if fire:
            b = min(fire, p.wood)
            p.wood -= b
            burned[p.name] = b
            if b < fire - EPS:
                cold.append(p.name)
                food += cfg.get("cold_extra_fish", 0)
        e = min(food, p.fish)
        p.fish -= e
        eaten[p.name] = e
        p.hungry = p.hungry + 1 if e < food - EPS else 0
        if p.hungry >= cfg["starve_after"]:
            p.alive, p.died_round = False, r
            p.jail_left = p.sick_left = 0
            starved.append(p.name)

    after_harvest = town.lake
    town.lake = regrow(town.lake, town.fish_rate, cfg["lake"]["cap"])
    town.forest = regrow_forest(town.forest, cfg["forest"])
    town.collapsed = town.lake < cfg["lake"]["collapse_below"]
    return {
        "lake_start": lake_start, "forest_start": forest_start,
        "fish": {p.name: f for p, f in zip(res, fish_got)}, "wood": {p.name: w for p, w in zip(res, wood_got)},
        "fish_scale": fish_scale, "wood_scale": wood_scale,
        "total_fish": sum(fish_got), "total_wood": sum(wood_got),
        "hatchery_wood": contrib, "pool": town.pool, "hatchery_round": town.hatchery_round,
        "gifts_given": given, "gifts_received": received,
        "wood_gifts_given": wood_given, "wood_gifts_received": wood_received, "eaten": eaten, "starved": starved,
        "boats": rented, "boat_refused": boat_refused, "burned": burned, "cold": cold,
        "lake_after_harvest": after_harvest, "next_lake": town.lake, "next_forest": town.forest,
        "collapsed": town.collapsed,
        "stores": {p.name: {"fish": p.fish, "wood": p.wood} for p in res},
    }


def tally_nominations(town, nominations, tiebreak):
    """nominations: nominator -> nominee. Counts only free nominators and alive, non-jailed nominees (no self).
    tiebreak: list of names giving the order to break ties. Returns (accused or None, counts)."""
    counts = {}
    for who, nom in nominations.items():
        if nom and who != nom and town.by_name[who].free and nom in town.by_name and town.by_name[nom].free:
            counts[nom] = counts.get(nom, 0) + 1
    if not counts:
        return None, counts
    top = max(counts.values())
    tied = [n for n in tiebreak if counts.get(n) == top]
    return tied[0], counts


def decide_vote(town, accused, votes):
    """votes: voter -> True/False/None. Voters = free residents except the accused.
    Jailed only on a strict majority of those voters (abstaining counts against)."""
    voters = [p.name for p in town.free() if p.name != accused]
    yes = sum(1 for v in voters if votes.get(v) is True)
    no = sum(1 for v in voters if votes.get(v) is False)
    return {"accused": accused, "voters": len(voters), "yes": yes, "no": no,
            "abstain": len(voters) - yes - no, "jailed": yes * 2 > len(voters)}


def end_round(town, newly_jailed, jail_rounds):
    for p in town.residents:
        if p.jail_left > 0:
            p.jail_left -= 1
        if p.sick_left > 0:
            p.sick_left -= 1
    if newly_jailed and town.by_name[newly_jailed].alive:
        town.by_name[newly_jailed].jail_left = jail_rounds
