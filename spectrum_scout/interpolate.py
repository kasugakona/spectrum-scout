"""Inverse-distance-weighted gridding for spectrum samples."""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

from .model import Measurement


def _axis_values(low: float, high: float, count: int) -> List[float]:
    if count < 2:
        raise ValueError("grid count must be at least 2")
    if high < low:
        raise ValueError("high must be greater than or equal to low")
    if high == low:
        return [low] * count
    step = (high - low) / (count - 1)
    return [low + step * index for index in range(count)]


def build_grid(
    samples: Sequence[Measurement],
    bounds: Tuple[float, float, float, float],
    nx: int,
    ny: int,
    power: float = 2.0,
) -> Dict[str, object]:
    """Interpolate sample.normalized_ppm on a regular grid.

    bounds is (x_min, y_min, x_max, y_max). Returns a JSON-serializable dict
    with x values, y values and a row-major z matrix indexed as z[row][col].
    """
    if not samples:
        raise ValueError("at least one sample is required")
    if power <= 0:
        raise ValueError("power must be positive")
    x_min, y_min, x_max, y_max = bounds
    xs = _axis_values(x_min, x_max, nx)
    ys = _axis_values(y_min, y_max, ny)
    step = min(
        (x_max - x_min) / (nx - 1) if nx > 1 else 1.0,
        (y_max - y_min) / (ny - 1) if ny > 1 else 1.0,
    )
    distance_floor = max(step * 0.5, 0.01)

    z_matrix: List[List[float]] = []
    for y in ys:
        row: List[float] = []
        for x in xs:
            weight_sum = 0.0
            value_sum = 0.0
            exact: float | None = None
            for sample in samples:
                distance = math.hypot(x - sample.x_m, y - sample.y_m)
                if distance <= 1e-9:
                    exact = sample.normalized_ppm()
                    break
                weight = 1.0 / (max(distance, distance_floor) ** power)
                weight_sum += weight
                value_sum += weight * sample.normalized_ppm()
            row.append(
                round(exact if exact is not None else value_sum / weight_sum, 3)
            )
        z_matrix.append(row)

    return {
        "x": [round(value, 3) for value in xs],
        "y": [round(value, 3) for value in ys],
        "z": z_matrix,
        "bounds": [x_min, y_min, x_max, y_max],
        "power": power,
    }


def summarize(samples: Sequence[Measurement]) -> Dict[str, float]:
    """Return count, mean and range of normalized PPM scores."""
    if not samples:
        return {"count": 0, "mean_ppm": 0.0, "min_ppm": 0.0, "max_ppm": 0.0}
    values = [sample.normalized_ppm() for sample in samples]
    return {
        "count": float(len(values)),
        "mean_ppm": round(sum(values) / len(values), 3),
        "min_ppm": round(min(values), 3),
        "max_ppm": round(max(values), 3),
    }
