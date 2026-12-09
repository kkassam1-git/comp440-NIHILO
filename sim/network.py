"""Topology lives here only: everything else asks `neighbors`."""
import networkx as nx


def build_graph(kind, n):
    if kind == "mesh":
        return nx.complete_graph(n)
    if kind == "star":  # slot 0 is the hub
        return nx.star_graph(n - 1)
    if kind == "ring":
        return nx.cycle_graph(n)
    if kind == "chain":
        return nx.path_graph(n)
    raise ValueError(f"unknown network '{kind}' (use mesh, ring, star or chain)")


def neighbors(graph, slot):
    return sorted(graph.neighbors(slot))
