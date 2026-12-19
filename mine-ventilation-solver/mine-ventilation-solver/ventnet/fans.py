"""Single forward fan at fixed reference density and efficiency."""

from dataclasses import dataclass

from .resistance import finite, positive


def power_kw(q: float, head: float, efficiency: float) -> float:
    if positive(efficiency, "efficiency") > 1:
        raise ValueError("Efficiency must be in (0, 1]")
    if finite(q, "fan flow") < 0 or finite(head, "head") < 0:
        raise ValueError("Forward power requires non-negative flow and head")
    return q * head / (1000 * efficiency)


@dataclass(frozen=True)
class Fan:
    """H_1(q) = a + b*q + c*q². Rated flow limits apply to q/s."""

    edge: str
    a: float
    b: float = 0.0
    c: float = 0.0
    speed: float = 1.0
    efficiency: float = 0.75
    q_min: float = 0.0
    q_max: float | None = None

    def __post_init__(self):
        if not isinstance(self.edge, str) or not self.edge.strip():
            raise ValueError("A fan needs an edge ID")
        positive(self.a, "fan shutoff pressure")
        if finite(self.b, "b") > 0 or finite(self.c, "c") > 0:
            raise ValueError("Only constant or descending fan curves (b, c <= 0) are supported")
        if not 0 <= finite(self.speed, "speed") <= 1:
            raise ValueError("Speed must be a fraction in [0, 1]")
        if not 0 < finite(self.efficiency, "efficiency") <= 1:
            raise ValueError("Efficiency must be in (0, 1]")
        if finite(self.q_min, "minimum rated flow") < 0:
            raise ValueError("Minimum rated flow must be non-negative")
        if self.q_max is not None and finite(self.q_max, "maximum rated flow") <= self.q_min:
            raise ValueError("Invalid rated flow interval")

    def pressure(self, q: float) -> float:
        """Pa. Negative trial flows have a monotone extension for iteration only."""
        s = self.speed
        return self.a * s * s + self.b * s * q + self.c * q * abs(q) if s else 0.0

    def derivative(self, q: float) -> float:
        return self.b * self.speed + 2 * self.c * abs(q) if self.speed else 0.0

    def domain_error(self, q: float) -> str | None:
        if not self.speed:
            return None
        if q < 0:
            return "Reverse flow through a running fan is outside the model"
        rated = q / self.speed
        if rated < self.q_min or (self.q_max is not None and rated > self.q_max):
            return "Operating point outside the rated fan flow range"
        if self.pressure(q) < 0:
            return "Operating point requires negative fan pressure"
        return None
