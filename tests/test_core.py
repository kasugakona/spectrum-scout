import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from spectrum_scout.cli import analyze_bands, demo_measurements, generate, generate_report
from spectrum_scout.interpolate import build_grid, summarize
from spectrum_scout.model import BAND_RANGES_MHZ, Measurement, filter_band, load_csv, save_csv


class ModelTests(unittest.TestCase):
    def test_validate_accepts_good_row(self):
        item = Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 40).validate()
        self.assertEqual(item.normalized_ppm(), 40)

    def test_validate_rejects_bad_occupancy(self):
        with self.assertRaises(ValueError):
            Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 120).validate()

    def test_band_filter_bounds_inclusive(self):
        rows = [
            Measurement("2026-12-29T10:00:00+08:00", 0, 0, 430.0, -70, 40),
            Measurement("2026-12-29T10:00:01+08:00", 0, 0, 440.0, -70, 50),
            Measurement("2026-12-29T10:00:02+08:00", 0, 0, 441.0, -70, 60),
        ]
        self.assertEqual(len(filter_band(rows, 430, 440)), 2)


class InterpolateTests(unittest.TestCase):
    def test_grid_is_bounded_and_non_empty(self):
        rows = [
            Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 20),
            Measurement("2026-12-29T10:00:01+08:00", 10, 10, 433.92, -60, 80),
        ]
        grid = build_grid(rows, (0, 0, 10, 10), 11, 11)
        self.assertEqual(len(grid["x"]), 11)
        self.assertEqual(len(grid["y"]), 11)
        flat = [value for row in grid["z"] for value in row]
        self.assertGreaterEqual(min(flat), 0)
        self.assertLessEqual(max(flat), 100)

    def test_grid_requires_samples(self):
        with self.assertRaises(ValueError):
            build_grid([], (0, 0, 1, 1), 4, 4)

    def test_grid_hits_sample_values_at_vertices(self):
        rows = [
            Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 20),
            Measurement("2026-12-29T10:00:01+08:00", 10, 10, 433.92, -60, 80),
        ]
        grid = build_grid(rows, (0, 0, 10, 10), 3, 3)
        self.assertAlmostEqual(grid["z"][0][0], 20, places=0)
        self.assertAlmostEqual(grid["z"][-1][-1], 80, places=0)

    def test_grid_rejects_bad_axis_count_and_power(self):
        rows = [Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 20)]
        with self.assertRaises(ValueError):
            build_grid(rows, (0, 0, 1, 1), 1, 4)
        with self.assertRaises(ValueError):
            build_grid(rows, (0, 0, 1, 1), 4, 4, power=0)

    def test_summarize_reports_range(self):
        rows = [
            Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 20),
            Measurement("2026-12-29T10:00:01+08:00", 1, 0, 433.92, -60, 80),
        ]
        stats = summarize(rows)
        self.assertEqual(stats["count"], 2.0)
        self.assertEqual(stats["mean_ppm"], 50.0)
        self.assertEqual(stats["min_ppm"], 20.0)
        self.assertEqual(stats["max_ppm"], 80.0)


class CliTests(unittest.TestCase):
    def test_demo_has_all_bands(self):
        rows = demo_measurements()
        self.assertGreater(len(rows), 100)
        self.assertEqual({band_for(row.frequency_mhz) for row in rows}, {name for name, _, _ in BAND_RANGES_MHZ})

    def test_generate_writes_three_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = generate(Path(tmp), 12, 8)
            self.assertTrue(paths["csv"].exists())
            self.assertTrue(paths["html"].exists())
            payload = json.loads(paths["json"].read_text(encoding="utf-8"))
            self.assertIn("UHF 关键", payload)
            html = paths["html"].read_text(encoding="utf-8")
            self.assertIn("频谱斥候", html)
            self.assertIn("DATA =", html)

    def test_generate_report_roundtrips_csv(self):
        rows = [
            Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 20),
            Measurement("2026-12-29T10:00:05+08:00", 5, 0, 433.92, -68, 42),
            Measurement("2026-12-29T10:00:10+08:00", 0, 5, 97.75, -62, 55),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "in.csv"
            save_csv(csv_path, rows)
            self.assertEqual([m.frequency_mhz for m in load_csv(csv_path)], [433.92, 433.92, 97.75])
            paths = generate_report(Path(tmp) / "out", load_csv(csv_path), 6, 6)
            payload = json.loads(paths["json"].read_text(encoding="utf-8"))
            self.assertEqual(payload["UHF 关键"]["stats"]["count"], 2)
            self.assertEqual(payload["FM 广播"]["stats"]["count"], 1)
            self.assertNotIn("航空 VHF", payload)

    def test_report_cli_from_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "in.csv"
            save_csv(
                csv_path,
                [Measurement("2026-12-29T10:00:00+08:00", 0, 0, 433.92, -70, 20)],
            )
            env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "spectrum_scout.cli", "report", str(csv_path), "--out", str(Path(tmp) / "out"), "--nx", "4", "--ny", "3"],
                cwd=Path(__file__).resolve().parents[1],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((Path(tmp) / "out" / "heatmap.html").exists())
            self.assertIn("UHF 关键", result.stdout)

    def test_hotspot_ordering_is_preserved(self):
        rows = demo_measurements()
        fm = [r for r in rows if r.frequency_mhz == 97.75]
        at_hotspot = next(r.occupancy_pct for r in fm if r.x_m == 10.0 and r.y_m == 7.0)
        at_corner = next(r.occupancy_pct for r in fm if r.x_m == 0.0 and r.y_m == 0.0)
        self.assertGreater(at_hotspot, at_corner)

    def test_invalid_measurement_raises(self):
        bad = replace(demo_measurements()[0], x_m=float("nan"))
        with self.assertRaises(ValueError):
            bad.validate()


def band_for(frequency_mhz):
    for name, low, high in BAND_RANGES_MHZ:
        if low <= frequency_mhz <= high:
            return name
    return None


if __name__ == "__main__":
    unittest.main()
