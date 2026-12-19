"""Immutable inputs. A scenario is a new value, never an in-place edit."""

from dataclasses import dataclass, replace

from .fans import Fan
from .resistance import finite, positive


def _label(value: str, field: str):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 100
        or not value.isprintable()
        or value != value.strip()
    ):
        raise ValueError(f"{field} must be 1–100 printable characters without surrounding spaces")


@dataclass(frozen=True)
class Airway:
    id: str
    start: str
    end: str
    resistance: float
    area: float | None = None
    regulator_R: float = 0.0
    nvp: float = 0.0
    min_flow: float | None = None
    min_velocity: float | None = None
    max_velocity: float | None = None

    def __post_init__(self):
        for key in ("id", "start", "end"):
            _label(getattr(self, key), key)
        if self.start == self.end:
            raise ValueError(f"{self.id} is a self-loop")
        finite(self.nvp, "nvp")
        for key in ("resistance", "regulator_R", "min_flow", "min_velocity", "max_velocity"):
            value = getattr(self, key)
            if value is None and key.startswith(("min_", "max_")):
                continue
            if finite(value, key) < 0:
                raise ValueError(f"{key} must be non-negative")
        if self.area is not None:
            positive(self.area, "area")
        if self.min_velocity is not None or self.max_velocity is not None:
            if self.area is None:
                raise ValueError("Velocity limits require an area")
            if (
                self.min_velocity is not None
                and self.max_velocity is not None
                and self.max_velocity < self.min_velocity
            ):
                raise ValueError("Velocity limits are inverted")

    @property
    def total_R(self) -> float:
        return self.resistance + self.regulator_R


@dataclass(frozen=True)
class Network:
    name: str
    airways: tuple[Airway, ...]
    fan: Fan | None = None
    positions: tuple[tuple[str, float, float], ...] = ()

    def __post_init__(self):
        _label(self.name, "name")
        object.__setattr__(self, "airways", tuple(self.airways))
        object.__setattr__(self, "positions", tuple(tuple(p) for p in self.positions))
        if not self.airways or not all(isinstance(e, Airway) for e in self.airways):
            raise ValueError("Provide at least one airway")
        if len(set(self.ids)) != len(self.airways):
            raise ValueError("Duplicate airway ID")
        if self.fan is not None and (
            not isinstance(self.fan, Fan) or self.fan.edge not in self.ids
        ):
            raise ValueError("Unknown fan edge")
        if self.positions:
            if len(self.positions) != len(self.nodes) or {p[0] for p in self.positions} != set(
                self.nodes
            ):
                raise ValueError("Positions must cover every junction exactly once")
            for _, x, y in self.positions:
                finite(x, "x")
                finite(y, "y")
            if len({(x, y) for _, x, y in self.positions}) != len(self.nodes):
                raise ValueError("Node positions must be distinct")

    @property
    def nodes(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(v for e in self.airways for v in (e.start, e.end)))

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(e.id for e in self.airways)

    def edge(self, edge_id: str) -> Airway:
        return self.airways[self.ids.index(edge_id)]

    def edit(self, edge_id: str, **changes) -> "Network":
        edges = list(self.airways)
        i = self.ids.index(edge_id)
        edges[i] = replace(edges[i], **changes)
        return replace(self, airways=tuple(edges))

    def with_speed(self, speed: float) -> "Network":
        if self.fan is None:
            raise ValueError("This network has no fan")
        return replace(self, fan=replace(self.fan, speed=speed))

    def scaled(self, edge_ids, factor: float) -> "Network":
        """Scale the selected base resistances, leaving regulator settings untouched."""
        positive(factor, "resistance factor")
        selected = set(edge_ids)
        if not selected.issubset(self.ids):
            raise ValueError("Unknown stress-test airway")
        return replace(
            self,
            airways=tuple(
                replace(e, resistance=e.resistance * factor) if e.id in selected else e
                for e in self.airways
            ),
        )
