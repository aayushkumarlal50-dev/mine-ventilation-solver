"""A fundamental cycle for each non-tree edge of a connected multigraph."""

import networkx as nx
import numpy as np

from .models import Network
from .network import build_network


def build_loop_matrix(network: Network) -> np.ndarray:
    graph = build_network(network)
    tree = nx.minimum_spanning_tree(graph, weight="weight", algorithm="kruskal")
    selected = {i for _, _, i in tree.edges(keys=True)}
    chords = [j for j, e in enumerate(network.airways) if e.id not in selected]
    C = np.zeros((len(chords), len(network.airways)))
    for row, j in enumerate(chords):
        chord = network.airways[j]
        C[row, j] = 1
        path = nx.shortest_path(tree, chord.end, chord.start)
        for u, v in zip(path, path[1:]):
            data = next(iter(tree[u][v].values()))
            k = data["index"]
            C[row, k] = 1 if network.airways[k].start == u else -1
    # Chord columns form an identity matrix, so the rows are independent.
    return C
