from dataclasses import replace

import numpy as np
import pytest

from ventnet import Airway, Fan, Network, SolverOptions, solve
from ventnet.checks import check_limits
from ventnet.io import EXAMPLES, load_network


def test_single_loop_zero_seed():
    n = Network("loop", (Airway("a", "u", "v", 0.2), Airway("f", "v", "u", 0)), Fan("f", 500))
    s = solve(n, initial_flows=[0.0, 0.0])
    assert s.valid
    np.testing.assert_allclose(s.flows, 50.0)


def test_nvp_only():
    n = Network("natural", (Airway("a", "u", "v", 1, nvp=-100), Airway("b", "v", "u", 3)))
    s = solve(n)
    assert s.valid and s.power_kw == 0
    np.testing.assert_allclose(s.flows, [-5, -5])
    assert s.energy_error_w == pytest.approx(0, abs=1e-7)


def test_analytical_two_face(mine):
    s = solve(mine)
    assert s.valid
    np.testing.assert_allclose(
        s.flows, [42.271149, 24.761866, 24.761866, 17.509283, 17.509283, 42.271149], atol=1e-6
    )
    assert s.power_kw == pytest.approx(47.491917, abs=1e-6)
    with pytest.raises(ValueError):
        s.flows[0] = 0


def test_balanced_warm_start(mine):
    for x in ([0] * 6, [36, 20, 20, 16, 16, 36], [-30, -15, -15, -15, -15, -30]):
        s = solve(mine, initial_flows=x)
        assert s.valid
        np.testing.assert_allclose(s.flows, solve(mine).flows, atol=1e-6)
    with pytest.raises(ValueError, match="balanced"):
        solve(mine, initial_flows=[1] * 6)


def test_reorientation_and_order(mine):
    changed = mine.edit("B1", start="Face B", end="Split", min_flow=None)
    flipped = solve(replace(changed, airways=tuple(reversed(changed.airways))))
    expected = solve(mine)
    for e in mine.ids:
        assert flipped.flow(e) == pytest.approx(expected.flow(e) * (-1 if e == "B1" else 1))


def test_passive_tree_reversal(book):
    s = solve(book.edit("3", regulator_R=0))
    assert s.valid and s.flow("7") < 0 and s.flow("8") < 0


def test_no_drive(mine):
    s = solve(mine.with_speed(0))
    assert s.valid and not s.power_kw and not s.fan_pressure
    np.testing.assert_array_equal(s.flows, 0.0)
    assert not any(c.passed for c in check_limits(s))


def test_failed_solve(mine):
    s = solve(mine, SolverOptions(max_sweeps=1))
    assert not s.valid and s.power_kw is None
    with pytest.raises(ValueError):
        check_limits(s)


def test_limit_signs(mine):
    s = solve(
        mine.with_speed(0).edit("R1", nvp=-1000).edit("A1", min_velocity=0.1, max_velocity=0.2)
    )
    assert s.valid
    checks = check_limits(s)
    assert [x.passed for x in checks] == [False, True, False, False]


@pytest.mark.parametrize("file", list(EXAMPLES.glob("*.json")), ids=lambda f: f.stem)
def test_conservation(file):
    s = solve(load_network(file))
    assert s.valid
    assert np.max(np.abs(s.node_residuals)) < 1e-8
    assert np.max(np.abs(s.loop_residuals)) < 1e-5
    assert abs(s.energy_error_w) < 0.002
    assert s.history[-1].correction <= 1e-7
