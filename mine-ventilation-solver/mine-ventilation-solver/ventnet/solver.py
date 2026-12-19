"""Sequential Hardy Cross with balanced loop updates and physical domain checks."""

from dataclasses import dataclass

import numpy as np

from .fans import power_kw
from .loops import build_loop_matrix
from .models import Network
from .network import incidence_matrix
from .resistance import positive


@dataclass(frozen=True)
class SolverOptions:
    pressure_tol: float = 1e-5
    continuity_tol: float = 1e-8
    correction_tol: float = 1e-7
    max_sweeps: int = 500
    damping: float = 1.0

    def __post_init__(self):
        for key in ("pressure_tol", "continuity_tol", "correction_tol", "damping"):
            positive(getattr(self, key), key)
        if self.damping > 1:
            raise ValueError("Damping must be in (0, 1]")
        if type(self.max_sweeps) is not int or self.max_sweeps < 1:
            raise ValueError("max_sweeps must be a positive integer")


@dataclass(frozen=True)
class Sweep:
    pressure: float
    continuity: float
    correction: float


@dataclass(frozen=True, eq=False)
class SolverResult:
    network: Network
    flows: np.ndarray
    losses: np.ndarray
    net_pressure: np.ndarray
    node_residuals: np.ndarray
    loop_residuals: np.ndarray
    history: tuple[Sweep, ...]
    converged: bool
    domain_error: str | None
    fan_flow: float | None
    fan_pressure: float | None
    power_kw: float | None
    energy_error_w: float

    @property
    def valid(self) -> bool:
        return self.converged and self.domain_error is None

    @property
    def iterations(self) -> int:
        return len(self.history)

    @property
    def message(self) -> str:
        if not self.converged:
            return f"No convergence after {self.iterations} sweeps"
        return self.domain_error or "Converged"

    def flow(self, edge_id: str) -> float:
        return float(self.flows[self.network.ids.index(edge_id)])


def _maximum(values):
    return float(np.max(np.abs(values), initial=0.0))


def coefficients(network: Network) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Net directed drop = quadratic*q*abs(q) + linear*q - head."""
    quadratic = np.array([e.total_R for e in network.airways], dtype=float)
    linear = np.zeros_like(quadratic)
    head = np.array([e.nvp for e in network.airways], dtype=float)
    fan = network.fan
    if fan and fan.speed:
        k = network.ids.index(fan.edge)
        head[k] += fan.a * fan.speed**2
        linear[k] = -fan.b * fan.speed
        quadratic[k] -= fan.c
    return quadratic, linear, head


def solve(
    network: Network, options: SolverOptions | None = None, *, initial_flows=None
) -> SolverResult:
    """Solve a closed network. Inspect result.valid before using a duty point.

    An optional warm start is in airway order and must conserve volume at all
    junctions. All returned arrays are read-only. No power is reported on failure.
    """
    with np.errstate(over="raise", divide="raise", invalid="raise"):
        try:
            return _solve(network, options or SolverOptions(), initial_flows)
        except FloatingPointError as exc:
            raise ValueError("Numerical overflow. Check SI units and input magnitudes") from exc


def _solve(net, opt, initial):
    C = build_loop_matrix(net)
    B = incidence_matrix(net)
    a, b, h = coefficients(net)
    # A nonzero source seeds a circulation. A zero-head network starts at rest.
    cycle_a = (C * C) @ a
    if initial is None:
        drive = C @ h
        q = C.T @ (np.sign(drive) * np.sqrt(np.abs(drive) / cycle_a))
    else:
        q = np.array(initial, dtype=float, copy=True)
        if q.shape != a.shape or not np.isfinite(q).all() or _maximum(B @ q) > opt.continuity_tol:
            raise ValueError("Initial flows must be finite and balanced, in airway order")

    history = []
    converged = False
    for _ in range(opt.max_sweeps):
        largest = 0.0
        for row, curvature in zip(C, cycle_a):
            # Re-evaluate after every update, including all shared branches.
            residual = float(row @ (a * q * np.abs(q) + b * q - h))
            slope = float((row * row) @ (2 * a * np.abs(q) + b))
            if not residual:
                continue
            # For x|x|, the increment over a step t is at least t²/2
            # in the direction of that step. This bound also works at zero slope.
            bound = float(np.sqrt(2 * abs(residual) / curvature))
            step = -np.copysign(min(abs(residual) / slope if slope else bound, bound), residual)
            step *= opt.damping
            # If the scalar residual overshoots, backtrack along this cycle only.
            trial = q + row * step
            while (
                abs(row @ (a * trial * np.abs(trial) + b * trial - h)) > abs(residual)
                and abs(step) > 1e-14
            ):
                step *= 0.5
                trial = q + row * step
            q = trial
            largest = max(largest, abs(float(step)))

        net_pressure = a * q * np.abs(q) + b * q - h
        nodes = B @ q
        loops = C @ net_pressure
        record = Sweep(_maximum(loops), _maximum(nodes), largest)
        history.append(record)
        if (
            record.pressure <= opt.pressure_tol
            and record.continuity <= opt.continuity_tol
            and largest <= opt.correction_tol
        ):
            converged = True
            break

    fan = net.fan
    error = fan_flow = fan_pressure = None
    power = 0.0 if converged else None
    loss = np.array([e.total_R for e in net.airways]) * q * np.abs(q)
    if fan:
        k = net.ids.index(fan.edge)
        fan_flow = float(q[k])
        fan_pressure = fan.pressure(fan_flow)
        error = fan.domain_error(fan_flow)
        if error or not converged:
            power = None
        elif fan.speed:
            power = power_kw(fan_flow, fan_pressure, fan.efficiency)
    for arr in (q, loss, net_pressure, nodes, loops):
        arr.setflags(write=False)
    # Positive error denotes a surplus of supplied air power.
    return SolverResult(
        net,
        q,
        loss,
        net_pressure,
        nodes,
        loops,
        tuple(history),
        converged,
        error,
        fan_flow,
        fan_pressure,
        power,
        float(-q @ net_pressure),
    )
