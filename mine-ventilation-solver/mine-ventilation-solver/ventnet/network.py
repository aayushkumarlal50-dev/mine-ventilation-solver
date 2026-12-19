"""Network topology with one column per airway, including parallel edges."""

import networkx as nx
import numpy as np

from .models import Network


def build_network(network: Network) -> nx.MultiGraph:
    graph = nx.MultiGraph()
    ideal = nx.Graph()
    for i, e in enumerate(network.airways):
        graph.add_edge(e.start, e.end, key=e.id, index=i, weight=e.total_R)
        if not e.total_R:
            # A cycle of ideal sources or perfect conductors is singular or inconsistent.
            if e.start in ideal and e.end in ideal and nx.has_path(ideal, e.start, e.end):
                raise ValueError("Zero-resistance cycle. Add a physical airway resistance")
            ideal.add_edge(e.start, e.end)
    if not nx.is_connected(graph):
        raise ValueError("Disconnected network. Join all components, including surface openings")
    if network.fan and network.fan.speed:
        e = network.edge(network.fan.edge)
        graph.remove_edge(e.start, e.end, key=e.id)
        closed = nx.has_path(graph, e.start, e.end)
        graph.add_edge(e.start, e.end, key=e.id, index=network.ids.index(e.id), weight=e.total_R)
        if not closed:
            raise ValueError("Running fan needs a closed circulation path")
    return graph


def incidence_matrix(network: Network) -> np.ndarray:
    rows = {node: i for i, node in enumerate(network.nodes)}
    B = np.zeros((len(rows), len(network.airways)))
    for j, e in enumerate(network.airways):
        B[rows[e.start], j] = 1
        B[rows[e.end], j] = -1
    return B
