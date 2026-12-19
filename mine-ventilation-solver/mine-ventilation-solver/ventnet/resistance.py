"""SI airway calculations. Use the density-specific Atkinson k, not Darcy f."""

from math import isfinite


def finite(value: float, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return value


def positive(value: float, label: str) -> float:
    if finite(value, label) <= 0:
        raise ValueError(f"{label} must be positive")
    return value


def resistance(k: float, length: float, perimeter: float, area: float) -> float:
    """Return Pa·s²/m⁶ at the density used for k (kg/m³)."""
    return (
        positive(k, "k")
        * positive(length, "length")
        * positive(perimeter, "perimeter")
        / positive(area, "area") ** 3
    )


def rectangular_resistance(k: float, length: float, width: float, height: float) -> float:
    positive(width, "width")
    positive(height, "height")
    return resistance(k, length, 2 * (width + height), width * height)


def friction_at_density(k_ref: float, density: float, reference: float = 1.2) -> float:
    return (
        positive(k_ref, "k_ref") * positive(density, "density") / positive(reference, "reference")
    )


def signed_loss(r: float, q: float) -> float:
    if finite(r, "resistance") < 0:
        raise ValueError("Resistance must be non-negative")
    return r * finite(q, "flow") * abs(q)


def velocity(q: float, area: float) -> float:
    return abs(finite(q, "flow")) / positive(area, "area")
