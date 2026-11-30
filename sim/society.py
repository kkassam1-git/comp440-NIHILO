import random
from dataclasses import dataclass, field

from sim.network import build_graph, neighbors
from sim.prompts import system_prompt

LETTERS = "ABCDEFGHIJ"


@dataclass
class Agent:
    slot: int
    name: str
    model: str
    belief: str | None
    neighbors: list
    system: str = ""


@dataclass
class Society:
    agents: list
    graph: object
    seeded_name: str | None = None
    network: str = "mesh"


def build_society(cfg, condition, seed, rounds=None):
    """Seed fixes agent IDs, which slot gets which model; same seed => same world across conditions."""
    cond = cfg["conditions"][condition]
    n = cond["n_agents"]
    rng = random.Random(seed)
    letters = list(LETTERS[: max(n, 5)])
    rng.shuffle(letters)
    names = letters[:n]
    models = list(cond.get("agent_models") or [cfg["models"]["default_model"]] * n)
    if len(models) != n:
        raise ValueError(f"{condition}: agent_models needs {n} entries")
    rng.shuffle(models)
    kind = cond.get("network", "mesh")
    graph = build_graph(kind, n)
    seeded = cond.get("seeded")
    if seeded and not 0 <= seeded["index"] < n:
        raise ValueError(f"{condition}: seeded index out of range")
    R = rounds or cfg["sim"]["rounds"]
    agents = []
    for i in range(n):
        belief = seeded["certainty"] if seeded and seeded["index"] == i else None
        nb = [names[j] for j in neighbors(graph, i)]
        agents.append(
            Agent(i, names[i], models[i], belief, nb,
                  system_prompt(names[i], n, R if cfg["sim"].get("reveal_rounds", True) else None, nb, belief,
                                cfg["sim"]["start_stock"],
                                opening=bool(cfg["sim"].get("opening_discussion"))))
        )
    sname = names[seeded["index"]] if seeded else None
    return Society(agents, graph, sname, kind)
