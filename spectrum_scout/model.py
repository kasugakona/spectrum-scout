"""Core data model for Spectrum Scout measurements.

A measurement is one frequency-domain sample taken at a known map position.
The prototype deliberately keeps the schema plain: CSV rows load into
Measurement records, and downstream code works with lists of records.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Measurement:
    """One spectrum sample at a map location."""

    timestamp: str
    x_m: float
    y_m: float
    frequency_mhz: float
    power_dbm: float
    occupancy_pct: float

    def validate(self) -> "Measurement":
        """Raise ValueError when a field is outside the supported range."""
        if not self.timestamp:
            raise ValueError("timestamp is required")
        try:
            datetime.fromisoformat(self.timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"invalid timestamp: {self.timestamp}") from exc
        for name in ("x_m", "y_m", "frequency_mhz", "power_dbm", "occupancy_pct"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be a finite number")
        if self.frequency_mhz <= 0:
            raise ValueError("frequency_mhz must be positive")
        if not 0 <= self.occupancy_pct <= 100:
            raise ValueError("occupancy_pct must be between 0 and 100")
        return self

    def normalized_ppm(self) -> float:
        """Map occupancy to a 0-100 PPM (power presence metric) score."""
        return max(0.0, min(100.0, float(self.occupancy_pct)))


BAND_RANGES_MHZ: Tuple[Tuple[str, float, float], ...] = (
    ("FM 广播", 87.5, 108.0),
    ("航空 VHF", 118.0, 137.0),
    ("UHF 关键", 430.0, 440.0),
    ("2.4 GHz ISM", 2400.0, 2483.5),
)


def band_for_frequency(frequency_mhz: float) -> Optional[str]:
    """Return the first known band containing frequency_mhz."""
    for name, low, high in BAND_RANGES_MHZ:
        if low <= frequency_mhz <= high:
            return name
    return None


def load_csv(path: Path) -> List[Measurement]:
    """Load and validate measurements from a CSV file."""
    path = Path(path)
    required = {
        "timestamp",
        "x_m",
        "y_m",
        "frequency_mhz",
        "power_dbm",
        "occupancy_pct",
    }
    rows: List[Measurement] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("CSV must contain a header row")
        missing = required.difference(reader.fieldnames)
        if missing:
            raise ValueError(f"CSV missing columns: {sorted(missing)}")
        for line_no, row in enumerate(reader, start=2):
            try:
                item = Measurement(
                    timestamp=row["timestamp"].strip(),
                    x_m=float(row["x_m"]),
                    y_m=float(row["y_m"]),
                    frequency_mhz=float(row["frequency_mhz"]),
                    power_dbm=float(row["power_dbm"]),
                    occupancy_pct=float(row["occupancy_pct"]),
                ).validate()
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid row {line_no}: {exc}") from exc
            rows.append(item)
    return rows


def save_csv(path: Path, measurements: Iterable[Measurement]) -> None:
    """Write measurements in the same column order used by load_csv."""
    path = Path(path)
    fields = [
        "timestamp",
        "x_m",
        "y_m",
        "frequency_mhz",
        "power_dbm",
        "occupancy_pct",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in measurements:
            item.validate()
            writer.writerow(
                {
                    "timestamp": item.timestamp,
                    "x_m": f"{item.x_m:.3f}",
                    "y_m": f"{item.y_m:.3f}",
                    "frequency_mhz": f"{item.frequency_mhz:.6f}",
                    "power_dbm": f"{item.power_dbm:.3f}",
                    "occupancy_pct": f"{item.occupancy_pct:.3f}",
                }
            )


def filter_band(
    measurements: Sequence[Measurement],
    low_mhz: float,
    high_mhz: float,
) -> List[Measurement]:
    """Keep samples whose frequency falls in [low_mhz, high_mhz]."""
    if low_mhz > high_mhz:
        raise ValueError("low_mhz must not exceed high_mhz")
    return [m for m in measurements if low_mhz <= m.frequency_mhz <= high_mhz]
