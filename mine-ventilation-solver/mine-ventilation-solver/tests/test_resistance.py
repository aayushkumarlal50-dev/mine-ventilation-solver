import pytest

from ventnet import Airway
from ventnet.checks import dilution_quantity, district_quantity
from ventnet.resistance import (
    friction_at_density,
    rectangular_resistance,
    resistance,
    signed_loss,
    velocity,
)


def test_geometry():
    assert rectangular_resistance(0.012, 500, 4, 3) == pytest.approx(84 / 1728)
    assert resistance(0.012, 500, 14, 24) == pytest.approx(84 / 1728 / 8)
    assert friction_at_density(0.012, 1.1) == pytest.approx(0.011)


def test_signs():
    assert signed_loss(0.5, -4) == -8
    assert signed_loss(0.5, 4) == 8
    assert velocity(-4, 2) == 2


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), None, False])
def test_invalid_geometry(bad):
    with pytest.raises(ValueError):
        resistance(0.012, 100, 12, bad)


@pytest.mark.parametrize(
    "data",
    [
        {"regulator_R": -1},
        {"max_velocity": 2},
        {"area": 0},
        {"nvp": float("inf")},
        {"area": 1, "min_velocity": 3, "max_velocity": 1},
    ],
)
def test_invalid_airway(data):
    with pytest.raises(ValueError):
        Airway("F", "v", "w", 0.2, **data)


def test_educational_checks():
    assert district_quantity(100, 600) == 25
    assert district_quantity(100, 10) == 10
    assert dilution_quantity(0.05, 0.005) == 10
    assert dilution_quantity(0.05, 0.006, 0.001) == 10
    with pytest.raises(ValueError):
        dilution_quantity(0.1, 0.004, 0.005)
    with pytest.raises(ValueError):
        district_quantity(-1, 20)
