"""Command-line entry point for Spectrum Scout."""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Sequence

from .interpolate import build_grid, summarize
from .model import BAND_RANGES_MHZ, Measurement, filter_band, save_csv
from .visualize import build_band_catalog, write_report


def demo_measurements() -> List[Measurement]:
    """Deterministic virtual field around a 20 m x 14 m room."""
    start = datetime(2026, 12, 29, 10, 0, tzinfo=timezone(timedelta(hours=8)))
    points = [
        (0.0, 0.0), (5.0, 0.0), (10.0, 0.0), (15.0, 0.0), (20.0, 0.0),
        (0.0, 7.0), (5.0, 7.0), (10.0, 7.0), (15.0, 7.0), (20.0, 7.0),
        (0.0, 14.0), (5.0, 14.0), (10.0, 14.0), (15.0, 14.0), (20.0, 14.0),
    ]
    hotspots = [(10.0, 7.0), (4.0, 3.0)]
    # (base occupancy %, hotspot peak %, Gaussian spread m) per band
    profiles = {
        "FM 广播": (24.0, 42.0, 6.0),
        "航空 VHF": (20.0, 28.0, 6.0),
        "UHF 关键": (16.0, 24.0, 6.0),
        "2.4 GHz ISM": (30.0, 50.0, 5.0),
    }
    rows: List[Measurement] = []
    index = 0
    for x, y in points:
        for band_name, low, high in BAND_RANGES_MHZ:
            center = (low + high) / 2
            base, peak, spread = profiles[band_name]
            for offset in (-0.25, 0.0, 0.25):
                frequency = center + offset
                distance = min(math.hypot(x - hx, y - hy) for hx, hy in hotspots)
                occupancy = max(5.0, min(96.0, base + peak * math.exp(-((distance / spread) ** 2))))
                power = -82.0 + occupancy * 0.28
                rows.append(
                    Measurement(
                        timestamp=(start + timedelta(seconds=index * 2)).isoformat(),
                        x_m=x,
                        y_m=y,
                        frequency_mhz=frequency,
                        power_dbm=round(power, 2),
                        occupancy_pct=round(occupancy, 2),
                    ).validate()
                )
                index += 1
    return rows


def analyze_bands(measurements: Sequence[Measurement], nx: int, ny: int) -> Dict[str, Dict[str, object]]:
    xs = [m.x_m for m in measurements]
    ys = [m.y_m for m in measurements]
    bounds = (min(xs), min(ys), max(xs), max(ys))
    results: Dict[str, Dict[str, object]] = {}
    for name, low, high in BAND_RANGES_MHZ:
        points = filter_band(measurements, low, high)
        if not points:
            continue
        results[name] = {
            "name": name,
            "low_mhz": low,
            "high_mhz": high,
            "points": [asdict(p) for p in points],
            "stats": summarize(points),
            "grid": build_grid(points, bounds, nx, ny),
        }
    return results


def generate(output_dir: Path, nx: int = 32, ny: int = 24) -> Dict[str, Path]:
    return generate_report(output_dir, demo_measurements(), nx, ny)


def generate_report(
    output_dir: Path, measurements: Sequence[Measurement], nx: int = 32, ny: int = 24
) -> Dict[str, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    measurements = list(measurements)
    if not measurements:
        raise ValueError("at least one measurement is required")
    save_csv(output_dir / "measurements.csv", measurements)
    band_results = analyze_bands(measurements, nx, ny)
    catalog = build_band_catalog(measurements)
    (output_dir / "heatmap_data.json").write_text(
        json.dumps(band_results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_report(output_dir / "heatmap.html", measurements, band_results, catalog)
    return {
        "csv": output_dir / "measurements.csv",
        "json": output_dir / "heatmap_data.json",
        "html": output_dir / "heatmap.html",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="频谱斥候轻量原型")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="生成演示数据、热力网格和 HTML 报告")
    gen.add_argument("--out", default="demo_output", help="输出目录")
    gen.add_argument("--nx", type=int, default=32, help="X 方向网格数（至少 2）")
    gen.add_argument("--ny", type=int, default=24, help="Y 方向网格数（至少 2）")
    inspect = sub.add_parser("inspect", help="读取 CSV 并打印频段摘要")
    inspect.add_argument("csv", help="测量 CSV 文件")
    report = sub.add_parser("report", help="从测量 CSV 生成热力网格和 HTML 报告")
    report.add_argument("csv", help="测量 CSV 文件")
    report.add_argument("--out", default="report_output", help="输出目录")
    report.add_argument("--nx", type=int, default=32, help="X 方向网格数（至少 2）")
    report.add_argument("--ny", type=int, default=24, help="Y 方向网格数（至少 2）")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "generate":
        if args.nx < 2 or args.ny < 2:
            raise SystemExit("--nx 和 --ny 必须至少为 2")
        paths = generate(Path(args.out), args.nx, args.ny)
        print("已生成：")
        for key, path in paths.items():
            print(f"  {key}: {path}")
        return 0
    if args.command == "report":
        from .model import load_csv

        measurements = load_csv(Path(args.csv))
        if args.nx < 2 or args.ny < 2:
            raise SystemExit("--nx 和 --ny 必须至少为 2")
        paths = generate_report(Path(args.out), measurements, args.nx, args.ny)
        print("已生成：")
        for key, path in paths.items():
            print(f"  {key}: {path}")
        for name, low, high in BAND_RANGES_MHZ:
            subset = filter_band(measurements, low, high)
            print(f"{name}: {summarize(subset)}")
        return 0
    if args.command == "inspect":
        from .model import load_csv

        data = load_csv(Path(args.csv))
        for name, low, high in BAND_RANGES_MHZ:
            subset = filter_band(data, low, high)
            print(f"{name}: {summarize(subset)}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
