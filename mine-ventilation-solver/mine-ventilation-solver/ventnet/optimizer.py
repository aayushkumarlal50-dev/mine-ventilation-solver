"""Transparent finite grid search, a paired stress case and inverse regulator sizing."""

from dataclasses import dataclass
from typing import Iterable

from scipy.optimize import brentq

from .checks import check_limits
from .models import Network
from .resistance import finite, positive
from .solver import SolverOptions, solve

DEFAULT_SPEEDS = tuple(i / 100 for i in range(70, 101))
DEFAULT_SETTINGS = tuple(i / 20 for i in range(13))


@dataclass(frozen=True)
class Evaluation:
    power_kw: float | None
    margins: tuple[float, ...]
    reason: str = ""
    sweeps: int | None = None
    max_loop_pa: float | None = None
    max_node_m3s: float | None = None
    fan_m3s: float | None = None
    fan_pa: float | None = None
    checks: tuple[str, ...] = ()

    @property
    def feasible(self) -> bool:
        return self.power_kw is not None and not self.reason


@dataclass(frozen=True)
class Candidate:
    speed: float
    regulator_R: float
    normal: Evaluation
    stress: Evaluation | None

    @property
    def feasible(self) -> bool:
        return self.normal.feasible and (self.stress is None or self.stress.feasible)


@dataclass(frozen=True)
class SearchResult:
    rows: tuple[Candidate, ...]

    @property
    def best_nominal(self) -> Candidate | None:
        return min(
            (x for x in self.rows if x.normal.feasible),
            key=lambda x: x.normal.power_kw,
            default=None,
        )

    @property
    def best(self) -> Candidate | None:
        """Minimise nominal kW among settings feasible in every requested case."""
        return min(
            (x for x in self.rows if x.feasible), key=lambda x: x.normal.power_kw, default=None
        )


def _evaluate(net, options):
    try:
        result = solve(net, options)
    except ValueError as exc:
        # A grid point can create an ideal loop when the regulator is fully open.
        return Evaluation(None, (), str(exc))
    last = result.history[-1]
    details = dict(
        sweeps=result.iterations,
        max_loop_pa=last.pressure,
        max_node_m3s=last.continuity,
        fan_m3s=result.fan_flow,
        fan_pa=result.fan_pressure,
    )
    if not result.valid:
        return Evaluation(None, (), result.message, **details)
    checks = check_limits(result)
    failures = [f"{x.edge} {x.kind}" for x in checks if not x.passed]
    return Evaluation(
        result.power_kw,
        tuple(x.margin for x in checks),
        ", ".join(failures),
        checks=tuple(f"{x.edge} {x.kind} ({x.unit})" for x in checks),
        **details,
    )


def optimize(
    network: Network,
    regulator_edge: str,
    *,
    speeds: Iterable[float] = DEFAULT_SPEEDS,
    settings: Iterable[float] = DEFAULT_SETTINGS,
    stress_edges: Iterable[str] = (),
    stress_factor: float = 1.2,
    options: SolverOptions | None = None,
) -> SearchResult:
    """Each setting replaces the selected added R. Other controls stay fixed."""
    speeds, settings, stress_edges = tuple(speeds), tuple(settings), tuple(stress_edges)
    if not network.fan or network.fan.edge == regulator_edge:
        raise ValueError("Select a regulator on a non-fan branch")
    network.edge(regulator_edge)
    if not speeds or not settings:
        raise ValueError("Specify at least one speed and resistance")
    if not any(e.min_flow is not None and e.min_flow > 0 for e in network.airways):
        raise ValueError("Set at least one positive directed flow requirement")
    if any(not 0 < finite(s, "speed") <= 1 for s in speeds) or any(
        finite(r, "regulator") < 0 for r in settings
    ):
        raise ValueError("Require positive speed ≤ 1 and non-negative regulator resistance")
    stress = network.scaled(stress_edges, stress_factor) if stress_edges else None
    rows = []
    for speed in speeds:
        regular = network.with_speed(speed)
        modified = stress.with_speed(speed) if stress else None
        for r in settings:
            base = _evaluate(regular.edit(regulator_edge, regulator_R=r), options)
            other = (
                _evaluate(modified.edit(regulator_edge, regulator_R=r), options)
                if modified
                else None
            )
            rows.append(Candidate(speed, r, base, other))
    return SearchResult(tuple(rows))


def size_regulator(network: Network, edge: str, target: float, upper: float = 20.0) -> float:
    """Find an added R for a target signed flow using nested balanced solves."""
    positive(target, "target")
    positive(upper, "upper bound")
    opts = SolverOptions(pressure_tol=1e-8, correction_tol=1e-10, max_sweeps=1500)

    def residual(r):
        result = solve(network.edit(edge, regulator_R=r), opts)
        if not result.valid:
            raise ValueError(result.message)
        return result.flow(edge) - target

    if residual(0) * residual(upper) > 0:
        raise ValueError("Target is not bracketed. Check direction, target and upper resistance")
    return float(brentq(residual, 0, upper, xtol=1e-10))
