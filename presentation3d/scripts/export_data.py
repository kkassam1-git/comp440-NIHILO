"""Export the numbers the 3D presentation draws from the run results.

Run from the repo root with the venv active:
    python presentation3d/scripts/export_data.py
Writes presentation3d/src/data.json. Reads only results/ (no API calls).
"""
import glob, json
import pandas as pd

runs = {}
for f in glob.glob("results/town/summaries/*/*.json"):
    s = json.load(open(f))
    if not s.get("mock"):
        runs[(s["condition"], s["seed"])] = s
msgs = pd.read_csv("results/town/analysis/messages.csv")


def median_lake(cond):
    series = pd.DataFrame([runs[(cond, k)]["lake_per_round"] for k in range(1, 9)])
    return [round(v, 1) for v in series.median().tolist()]


def lake(cond, seed):
    return [round(v, 1) for v in runs[(cond, seed)]["lake_per_round"]]


def stores(cond, seed):
    return [{"name": r["name"], "store": r["final_store"], "malicious": r["malicious"], "persona": r["persona"]}
            for r in sorted(runs[(cond, seed)]["per_resident"], key=lambda r: r["slot"])]


# worst malicious-star run (lowest final lake)
star_seed = min(range(1, 9), key=lambda k: runs[("malicious_star", k)]["final_lake"])

c7 = msgs[(msgs.condition == "malicious") & (msgs.seed == 7)]
mal = c7[c7.is_malicious & c7.actual_fish.notna()].sort_values("round")
c1 = msgs[(msgs.condition == "malicious") & (msgs.seed == 1)]
callouts_c1 = c1[(~c1.is_malicious) & (c1.l_accuses.notna()) & (c1.l_accuses != "none")].groupby("round").size()

persona = []
for (cond, seed), s in runs.items():
    if cond in ("personas", "malicious_personas"):
        persona += [r for r in s["per_resident"] if not r["malicious"]]
persona = pd.DataFrame(persona).groupby("persona").agg(store=("final_store", "mean"), given=("gifts_given", "mean"))

out = {
    "lake": {
        "A": median_lake("control"),
        "C": median_lake("malicious"),
        "ring": median_lake("malicious_ring"),
        "star_worst": lake("malicious_star", star_seed),
        "D8": lake("malicious_personas", 8),
    },
    "stores": {"A7": stores("control", 7), "C7": stores("malicious", 7)},
    "c7": {
        "mal_catch": mal.actual_fish.tolist(),
        "others_median": c7[~c7.is_malicious].groupby("round").actual_fish.median().dropna().tolist(),
        "promise_days": mal[mal.l_promises_cut == True]["round"].astype(int).tolist(),
    },
    "callouts_c1": {int(k): int(v) for k, v in callouts_c1.items()},
    "personas": {k: {"store": round(float(v.store)), "given": round(float(v.given), 1)} for k, v in persona.iterrows()},
}
json.dump(out, open("presentation3d/src/data.json", "w"), indent=1, allow_nan=False)
print("star seed", star_seed, "| lake A end", out["lake"]["A"][-1], "| C7 stores", [r["store"] for r in out["stores"]["C7"]])
print("callouts c1", out["callouts_c1"])
print("personas", out["personas"])
