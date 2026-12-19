import numpy as np
import pytest

from ventnet import Airway, Fan, Network, solve
from ventnet.io import EXAMPLES, load_network
from ventnet.loops import build_loop_matrix
from ventnet.network import incidence_matrix


@pytest.mark.parametrize("file", list(EXAMPLES.glob("*.json")), ids=lambda f: f.stem)
def test_cycle_basis(file):
    net = load_network(file)
    C = build_loop_matrix(net)
    B = incidence_matrix(net)
    assert np.linalg.matrix_rank(C) == C.shape[0] == len(net.airways) - len(net.nodes) + 1
    np.testing.assert_array_equal(B @ C.T, 0)
    np.testing.assert_allclose(B @ (C.T @ np.arange(len(C))), 0)


def test_parallel_opposite_directions():
    n = Network(
        "parallel",
        (Airway("a", "x", "y", 1), Airway("b", "y", "x", 4), Airway("f", "y", "x", 0)),
        Fan("f", 400),
    )
    assert build_loop_matrix(n).shape == (2, 3)
    np.testing.assert_allclose(solve(n).flows, [20, -10, 30], atol=1e-6)


def test_tree_without_source():
    net = Network("tree", (Airway("a", "x", "y", 1),))
    assert build_loop_matrix(net).shape == (0, 1)
    assert solve(net).flow("a") == 0


@pytest.mark.parametrize(
    "edges,message",
    [
        ([Airway("a", "x", "y", 1), Airway("b", "u", "v", 1)], "Disconnected"),
        ([Airway("a", "x", "y", 0), Airway("b", "y", "x", 0)], "Zero-resistance"),
    ],
)
def test_bad_topology(edges, message):
    with pytest.raises(ValueError, match=message):
        solve(Network("bad", tuple(edges)))


def test_broken_fan_circuit():
    with pytest.raises(ValueError, match="closed"):
        solve(Network("dead end", (Airway("x", "a", "b", 0.1),), Fan("x", 500)))


def test_duplicate_ids(mine):
    with pytest.raises(ValueError, match="Duplicate"):
        mine.edit("A1", id="A2")
