"""Editable teaching screens. These are not a compliance assessment."""

from dataclasses import dataclass

from .resistance import finite, velocity
from .solver import SolverResult


@dataclass(frozen=True)
class LimitCheck:
    edge: str
    kind: str
    actual: float
    limit: float
    unit: str
    upper: bool = False

    @property
    def margin(self) -> float:
        return self.limit - self.actual if self.upper else self.actual - self.limit

    @property
    def passed(self) -> bool:
        return self.margin >= -1e-7  # Roundoff allowance in the displayed SI unit.


def check_limits(result: SolverResult) -> list[LimitCheck]:
    """Supply minima are directed. Velocity bounds apply to speed magnitude."""
    if not result.valid:
        raise ValueError(result.message)
    checks = []
    for edge, q in zip(result.network.airways, result.flows):
        if edge.min_flow is not None:
            checks.append(LimitCheck(edge.id, "Min flow", float(q), edge.min_flow, "m³/s"))
        for label, limit, upper in (
            ("Min velocity", edge.min_velocity, False),
            ("Max velocity", edge.max_velocity, True),
        ):
            if limit is not None:
                checks.append(
                    LimitCheck(edge.id, label, velocity(float(q), edge.area), limit, "m/s", upper)
                )
    return checks


def district_quantity(workers: int, tonnes_per_day: float) -> float:
    """CMR 2017 §153(2)(a) worked example at a district LVC, m³/s."""
    if type(workers) is not int or workers < 0 or finite(tonnes_per_day, "production") < 0:
        raise ValueError("Use non-negative worker count and output")
    return max(6 * workers, 2.5 * tonnes_per_day) / 60


def dilution_quantity(emission: float, target: float, incoming: float = 0.0) -> float:
    """Dilute, well-mixed screening estimate, m³/s. Concentrations are fractions."""
    if (
        finite(emission, "gas rate") < 0
        or not 0 <= finite(incoming, "inlet fraction") < finite(target, "target fraction") < 1
    ):
        raise ValueError("Use non-negative gas rate and 0 ≤ inlet < target < 1")
    return emission / (target - incoming)
