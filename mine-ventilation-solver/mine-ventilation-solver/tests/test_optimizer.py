import pytest

from ventnet import SolverOptions
from ventnet.checks import LimitCheck
from ventnet.optimizer import optimize


def test_speed_only(mine):
    best = optimize(mine, "A2", settings=[0]).best
    assert best.speed == 0.92 and best.stress is None


def test_impossible(mine):
    study = optimize(mine.edit("A1", min_flow=900), "A2", speeds=[1.0], settings=[0.3])
    assert study.best is None and study.best_nominal is None
    assert "A1" in study.rows[0].normal.reason


def test_failed_inner_solve(mine):
    study = optimize(mine, "A2", speeds=[0.9], settings=[0], options=SolverOptions(max_sweeps=1))
    assert study.best is None and study.rows[0].normal.power_kw is None
    assert "convergence" in study.rows[0].normal.reason


def test_numerical_boundary():
    assert LimitCheck("a", "test", 18 - 2e-8, 18, "m³/s").passed
    assert not LimitCheck("a", "test", 18 - 2e-6, 18, "m³/s").passed


def test_target_required(book):
    with pytest.raises(ValueError, match="requirement"):
        optimize(book, "3")
