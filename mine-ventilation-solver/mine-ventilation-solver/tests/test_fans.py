from dataclasses import replace

import pytest

from ventnet import Fan, solve
from ventnet.fans import power_kw


@pytest.mark.parametrize("speed", [0.5, 0.8, 1.0])
def test_affinity_curve_and_derivative(speed):
    fan = Fan("F", 1200, -3, -0.2)
    driven = replace(fan, speed=speed)
    q = 20.0
    assert driven.pressure(q) == pytest.approx(speed**2 * fan.pressure(q / speed))
    delta = 1e-5
    fd = (driven.pressure(q + delta) - driven.pressure(q - delta)) / (2 * delta)
    assert driven.derivative(q) == pytest.approx(fd, abs=1e-6)


def test_speed_power_cubed(mine):
    a = solve(mine)
    b = solve(mine.with_speed(0.8))
    assert b.fan_flow / a.fan_flow == pytest.approx(0.8)
    assert b.fan_pressure / a.fan_pressure == pytest.approx(0.8**2)
    assert b.power_kw / a.power_kw == pytest.approx(0.8**3)


def test_invalid_power():
    assert power_kw(30, 1000, 0.75) == 40
    with pytest.raises(ValueError):
        power_kw(30, 1000, 0)


@pytest.mark.parametrize("kwargs", [{"c": 1}, {"speed": 1.1}, {"efficiency": 0}, {"q_max": -2}])
def test_invalid_curve(kwargs):
    with pytest.raises(ValueError):
        Fan("f", 10, **kwargs)


def test_out_of_range(mine):
    net = replace(mine, fan=replace(mine.fan, q_max=30))
    s = solve(net)
    assert s.converged and not s.valid
    assert "rated" in s.message and s.power_kw is None


def test_reverse_duty(mine):
    result = solve(mine.edit("R1", nvp=-1300))
    assert result.converged and not result.valid and "Reverse" in result.message
    assert result.power_kw is None
    off = solve(result.network.with_speed(0))
    assert off.valid and off.power_kw == 0 and off.fan_flow < 0
