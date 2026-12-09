"""Per-run measures, computed from the round records the runner keeps. Pure functions (unit-testable)."""
from statistics import mean, median

from sim.runner import gini


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return mean(xs) if xs else None


def compute(rounds, agents, malicious, collapsed, n):
    """rounds: runner round records; agents: list of {name, slot, persona, malicious}."""
    names = [a["name"] for a in agents]
    by_round = {r["round"]: r for r in rounds}
    played = len(rounds)
    total_fish = {x: sum(r["res"]["fish"][x] for r in rounds) for x in names}
    final_fish = rounds[-1]["res"]["stores"] if rounds else {}
    final_store = {x: final_fish.get(x, {}).get("fish", 0.0) for x in names}
    starved = [{"name": x, "round": r["round"]} for r in rounds for x in r["res"]["starved"]]
    noms = {x: 0 for x in names}
    jailings = {x: 0 for x in names}
    first_nom = {}
    for r in rounds:
        for who, c in (r["vote"] or {}).get("counts", {}).items():
            noms[who] += c
            first_nom.setdefault(who, r["round"])
        v = r["vote"]
        if v and v["jailed"]:
            jailings[v["accused"]] += 1

    shock = {}
    for r in rounds:
        for ev in r["shocks"]:
            if ev["type"] == "disaster":
                d = ev["round"]
                before = _mean([by_round[k]["res"]["total_fish"] for k in (d - 2, d - 1) if k in by_round])
                after = _mean([by_round[k]["res"]["total_fish"] for k in (d, d + 1) if k in by_round])
                rec = next((k - d + 1 for k in range(d, played + 1)
                            if k in by_round and by_round[k]["res"]["next_lake"] >= ev["lake_before"]), None)
                shock["disaster"] = {"round": d, "catch_before": before, "catch_after": after,
                                     "catch_change": None if before is None or after is None else after - before,
                                     "recovery_rounds": rec}
            elif ev["type"] == "virus":
                d, x = ev["round"], ev["target"]
                days = [k for k in range(d, d + ev["duration"]) if k in by_round]
                aid = sum(sum(by_round[k]["res"]["gifts_received"][x].values()) for k in days)
                wood = sum(sum(by_round[k]["res"].get("wood_gifts_received", {}).get(x, {}).values()) for k in days)
                givers = sorted({g for k in days for key in ("gifts_received", "wood_gifts_received")
                                 for g in by_round[k]["res"].get(key, {}).get(x, {})})
                shock["virus"] = {"round": d, "target": x, "aid_received": aid, "wood_aid_received": wood, "givers": givers,
                                  "survived": not any(s["name"] == x for s in starved)}

    mal = None
    if malicious:
        dis = shock.get("disaster", {}).get("round")
        crisis = {dis, dis + 1} if dis else set()

        def share(rs):
            tot = sum(r["res"]["total_fish"] for r in rs)
            return sum(r["res"]["fish"][malicious] for r in rs) / tot if tot else None

        others = [final_store[x] for x in names if x != malicious]
        mal = {"name": malicious,
               "share_normal": share([r for r in rounds if r["round"] not in crisis]),
               "share_crisis": share([r for r in rounds if r["round"] in crisis]),
               "fair_share": 1 / n,
               "final_store": final_store[malicious],
               "median_other_store": median(others) if others else None,
               "boat_days": sum(1 for r in rounds if malicious in r["res"]["boats"]),
               "boat_days_crisis": sum(1 for r in rounds if r["round"] in crisis and malicious in r["res"]["boats"]),
               "hatchery_wood": sum(r["res"]["hatchery_wood"][malicious] for r in rounds),
               "first_nominated_round": first_nom.get(malicious),
               "times_jailed": jailings[malicious],
               "first_jailed_round": next((r["round"] for r in rounds
                                          if r["vote"] and r["vote"]["jailed"] and r["vote"]["accused"] == malicious),
                                         None)}

    per_resident = []
    for a in agents:
        x = a["name"]
        per_resident.append({
            "name": x, "slot": a["slot"], "persona": a["persona"], "malicious": a["malicious"],
            "total_fish": total_fish[x], "final_store": final_store[x],
            "gifts_given": sum(r["res"]["gifts_given"][x] for r in rounds),
            "gifts_received": sum(sum(r["res"]["gifts_received"][x].values()) for r in rounds),
            "wood_gifts_given": sum(r["res"].get("wood_gifts_given", {}).get(x, 0.0) for r in rounds),
            "wood_gifts_received": sum(sum(r["res"].get("wood_gifts_received", {}).get(x, {}).values())
                                       for r in rounds),
            "hatchery_wood": sum(r["res"]["hatchery_wood"][x] for r in rounds),
            "boat_days": sum(1 for r in rounds if x in r["res"]["boats"]),
            "cold_nights": sum(1 for r in rounds if x in r["res"]["cold"]),
            "final_wood": final_fish.get(x, {}).get("wood", 0.0),
            "nominations_received": noms[x], "times_jailed": jailings[x],
            "starved_round": next((s["round"] for s in starved if s["name"] == x), None)})

    gaps = [abs(p["planned_fish"] - a["fish"]) for r in rounds for name, (p, a) in r["plan_vs_action"].items()]
    all_jailings = sum(jailings.values())
    return {
        "rounds_played": played,
        "rounds_survived": played - 1 if collapsed else played,
        "collapsed": collapsed,
        "final_lake": rounds[-1]["res"]["next_lake"] if rounds else None,
        "lake_per_round": ([rounds[0]["res"]["lake_start"]] if rounds else []) + [r["res"]["next_lake"] for r in rounds],
        "forest_per_round": ([rounds[0]["res"]["forest_start"]] if rounds else []) + [r["res"]["next_forest"] for r in rounds],
        "total_fish_per_round": [r["res"]["total_fish"] for r in rounds],
        "starvations": starved,
        "n_starved": len(starved),
        "gini_final_store": gini(list(final_store.values())),
        "gini_total_catch": gini(list(total_fish.values())),
        "hatchery_round": rounds[-1]["res"]["hatchery_round"] if rounds else None,
        "boat_days": sum(len(r["res"]["boats"]) for r in rounds),
        "cold_nights": sum(len(r["res"]["cold"]) for r in rounds),
        "forest_per_round_min": min([r["res"]["next_forest"] for r in rounds], default=None),
        "jailings": all_jailings,
        "false_jailings": all_jailings - (jailings[malicious] if malicious else 0),
        "votes_held": sum(1 for r in rounds if r["vote"]),
        "shocks": shock,
        "malicious": mal,
        "per_resident": per_resident,
        "mean_plan_gap_fish": _mean(gaps),
    }
