"""Printed results are external checks. The equations below are independent of C."""

import numpy as np
import pytest
from scipy.optimize import root

from ventnet import solve
from ventnet.io import EXAMPLES, load_network
from ventnet.network import incidence_matrix
from ventnet.optimizer import optimize, size_regulator


def test_parallel_example():
    r = solve(load_network(EXAMPLES / "series_parallel.json"))
    assert r.valid
    assert r.fan_flow == pytest.approx(25)
    assert r.flow("L") == pytest.approx(2 * r.flow("H"))


def test_mcpherson_7_2():
    s = solve(load_network(EXAMPLES / "mcpherson_7_2.json"))
    assert s.valid
    equivalent = s.fan_pressure / s.fan_flow**2
    assert equivalent == pytest.approx(0.548, abs=0.0005)
    assert equivalent == pytest.approx(0.548040336, abs=1e-8)


def test_mcpherson_7_5(book):
    forward = solve(book)
    assert forward.flow("3") == pytest.approx(10, abs=0.001)
    resistance = size_regulator(book, "3", 10)
    assert resistance == pytest.approx(11.398841, abs=0.000001)
    sized = solve(book.edit("3", regulator_R=resistance))
    assert sized.valid
    printed = {
        "1": 45.95,
        "2": 20.85,
        "3": 10,
        "4": 28.30,
        "5": 45.95,
        "6": 25.10,
        "7": 10.85,
        "8": 18.30,
        "9": 17.65,
        "10": 35.95,
    }
    for edge, q in printed.items():
        assert sized.flow(edge) == pytest.approx(q, abs=0.005)
    assert sized.flow("3") ** 2 * resistance == pytest.approx(1140, abs=0.5)
    with pytest.raises(ValueError, match="bracketed"):
        size_regulator(book, "3", 500)


@pytest.mark.parametrize("file", list(EXAMPLES.glob("*.json")), ids=lambda f: f.stem)
def test_against_mixed_pressure_flow_equations(file):
    """Solve junction pressures and branch flows directly. No loop basis or HC warm start."""
    net = load_network(file)
    B = incidence_matrix(net)[1:]
    m = len(net.airways)

    def equations(x):
        q, p = x[:m], x[m:]
        drops = np.array([e.total_R * u * abs(u) - e.nvp for e, u in zip(net.airways, q)])
        k = net.ids.index(net.fan.edge)
        drops[k] -= net.fan.pressure(q[k])
        return np.r_[B @ q, drops - B.T @ p]

    independent = root(equations, np.r_[np.full(m, 20.0), np.zeros(B.shape[0])], tol=1e-10)
    assert independent.success and np.max(abs(equations(independent.x))) < 1e-5
    np.testing.assert_allclose(independent.x[:m], solve(net).flows, atol=1e-6)


def _analytical(speed, r, rb):
    ra = 0.5 + r
    rp = (ra**-0.5 + rb**-0.5) ** -2
    q = speed * (1200 / (0.5 + rp)) ** 0.5
    return q * (rp / ra) ** 0.5, q * (rp / rb) ** 0.5, q * (1200 * speed**2 - 0.2 * q * q) / 750


def test_entire_grid(mine):
    study = optimize(mine, "A2", stress_edges=("B1", "B2"))
    assert len(study.rows) == 403
    assert sum(c.normal.feasible for c in study.rows) == 164
    assert sum(c.feasible for c in study.rows) == 123
    for c in study.rows:
        for case, rb in ((c.normal, 1), (c.stress, 1.2)):
            qa, qb, kw = _analytical(c.speed, c.regulator_R, rb)
            assert case.power_kw == pytest.approx(kw, abs=1e-6)
            np.testing.assert_allclose(case.margins, (qa - 18, qb - 16), atol=1e-6)
            assert case.feasible == (qa >= 18 - 1e-9 and qb >= 16 - 1e-9)
    normal, both = study.best_nominal, study.best
    assert (normal.speed, normal.regulator_R) == (0.84, 0.30)
    assert (both.speed, both.regulator_R) == (0.87, 0.40)
    assert normal.normal.power_kw == pytest.approx(27.947882, abs=1e-6)
    assert both.normal.power_kw == pytest.approx(30.977113, abs=1e-6)
    assert mine.fan.speed == 1 and mine.edge("A2").regulator_R == 0
