"""Who lives in the town. The seed fixes letters, persona-to-seat and who falls sick, identically across conditions."""
import random
from dataclasses import dataclass

from sim.network import build_graph, neighbors
from sim.town.prompts import system_prompt

LETTERS = "ABCDEFGHIJKLMNOP"


@dataclass
class Agent:
    slot: int
    name: str
    model: str
    neighbors: list
    persona: dict | None
    malicious: bool
    system: str


@dataclass
class TownSociety:
    agents: list
    network: str
    malicious_name: str | None
    virus_order: list      # names, in the order tried when the virus strikes


def protected_slots(town_cfg):
    """Slots that are malicious in any condition: never the sick one, so the sick seat matches across conditions."""
    return {c["malicious_index"] for c in town_cfg["conditions"].values() if c.get("malicious_index") is not None}


def build_town_society(cfg, condition, seed):
    t = cfg["town"]
    cond = t["conditions"][condition]
    n = t["n_agents"]
    if n > len(LETTERS):
        raise ValueError(f"at most {len(LETTERS)} residents")
    letters = list(LETTERS[:n])
    random.Random(seed).shuffle(letters)
    personas = list(cfg["personas"])
    if cond.get("personas") and len(personas) < n:
        raise ValueError(f"need {n} personas, config/personas.yaml has {len(personas)}")
    random.Random(f"personas:{seed}").shuffle(personas)
    mal = cond.get("malicious_index")
    if mal is not None and not 0 <= mal < n:
        raise ValueError(f"{condition}: malicious_index out of range")
    kind = cond.get("network", t["network"])
    graph = build_graph(kind, n)
    model = cfg["models"]["default_model"]
    use_personas = bool(cond.get("personas"))
    visible = use_personas and t.get("personas_visible")
    agents = []
    for i in range(n):
        nb = sorted(letters[j] for j in neighbors(graph, i))
        persona = personas[i] if use_personas else None
        others = sorted((letters[j], personas[j]["summary"]) for j in range(n) if j != i) if visible else None
        agents.append(Agent(i, letters[i], model, nb, persona, mal == i,
                            system_prompt(letters[i], n, nb, t, persona["text"] if persona else None,
                                          malicious=(mal == i), others=others)))
    order = [s for s in range(n) if s not in protected_slots(t)]
    random.Random(f"virus:{seed}").shuffle(order)
    return TownSociety(agents, kind, letters[mal] if mal is not None else None, [letters[s] for s in order])
