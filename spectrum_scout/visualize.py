"""Static, dependency-free HTML report for Spectrum Scout."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from .model import Measurement, filter_band


def build_band_catalog(measurements: Sequence[Measurement]) -> List[Dict[str, object]]:
    """Return bands that have at least one sample, with frequency bounds."""
    from .model import BAND_RANGES_MHZ

    catalog: List[Dict[str, object]] = []
    for name, low, high in BAND_RANGES_MHZ:
        count = len(filter_band(measurements, low, high))
        if count:
            catalog.append(
                {"name": name, "low_mhz": low, "high_mhz": high, "count": count}
            )
    return catalog


def write_report(
    output_path: Path,
    measurements: Sequence[Measurement],
    band_results: Dict[str, Dict[str, object]],
    band_catalog: Sequence[Dict[str, object]],
) -> None:
    """Write a self-contained HTML page with embedded JSON data."""
    output_path = Path(output_path)
    data = {
        "measurements": [asdict(item) for item in measurements],
        "bands": band_results,
        "catalog": list(band_catalog),
    }
    payload = json.dumps(data, ensure_ascii=False)
    html = _HTML_TEMPLATE.replace("__DATA__", payload)
    output_path.write_text(html, encoding="utf-8")


_HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>频谱斥候 · 频谱热力图原型</title>
<style>
  :root { color-scheme: light; font-family: system-ui, "Microsoft YaHei", sans-serif; }
  body { margin: 0; background: #f5f7fb; color: #172033; }
  header { background: #13213c; color: white; padding: 22px 28px; }
  header h1 { margin: 0 0 6px; font-size: 24px; }
  header p { margin: 0; opacity: .82; font-size: 14px; }
  main { display: grid; grid-template-columns: 300px 1fr; gap: 18px; padding: 20px 28px 40px; }
  .card { background: white; border-radius: 12px; padding: 16px; box-shadow: 0 2px 12px rgba(15,28,55,.08); }
  label { display: block; font-size: 13px; color: #5c6b84; margin: 12px 0 4px; }
  select, input { width: 100%; box-sizing: border-box; padding: 8px 10px; border: 1px solid #cbd5e1; border-radius: 7px; font: inherit; }
  button { margin-top: 14px; width: 100%; padding: 9px; border: 0; border-radius: 7px; background: #2563eb; color: white; font: inherit; cursor: pointer; }
  button:hover { background: #1d4ed8; }
  .stats { margin-top: 14px; font-size: 13px; line-height: 1.8; }
  .stats b { color: #0f172a; }
  canvas { width: 100%; height: auto; border-radius: 8px; border: 1px solid #dbe3ef; background: #fff; }
  .hint { color: #64748b; font-size: 12px; margin-top: 8px; }
  .legend { display: flex; gap: 12px; align-items: center; font-size: 12px; margin-top: 10px; color: #475569; }
  .swatch { width: 160px; height: 10px; border-radius: 4px; background: linear-gradient(90deg,#1d4ed8,#22c55e,#facc15,#ef4444); }
  @media (max-width: 820px) { main { grid-template-columns: 1fr; padding: 14px; } }
</style>
</head>
<body>
<header><h1>频谱斥候 · 频谱热力图原型</h1><p>将采样点转换为可复现的频段热力网格 — 课程结题展示版</p></header>
<main>
  <section class="card">
    <label for="band">频段</label>
    <select id="band"></select>
    <label for="agents">网格分辨率</label>
    <input id="agents" type="number" min="8" max="80" value="32">
    <button id="render">重新绘制</button>
    <div class="stats" id="stats"></div>
    <div class="hint">颜色越接近红色，表示该位置频段 PPM 强度越高。</div>
    <div class="legend"><span>低</span><span class="swatch"></span><span>高</span></div>
  </section>
  <section class="card">
    <canvas id="map" width="720" height="520"></canvas>
    <div class="hint" id="caption"></div>
  </section>
</main>
<script>
const DATA = __DATA__;
const canvas = document.getElementById('map');
const ctx = canvas.getContext('2d');
const bandSelect = document.getElementById('band');

DATA.catalog.forEach((b, i) => {
  const opt = document.createElement('option');
  opt.value = b.name; opt.textContent = `${b.name} (${b.low_mhz}–${b.high_mhz} MHz，${b.count} 点)`;
  bandSelect.appendChild(opt);
});

function colorFor(value) {
  const stops = [[0,[29,78,216]],[0.25,[34,197,94]],[0.5,[250,204,21]],[0.75,[249,115,22]],[1,[239,68,68]]];
  const v = Math.max(0, Math.min(1, value / 100));
  for (let i = 0; i < stops.length - 1; i++) {
    const [t0, c0] = stops[i], [t1, c1] = stops[i + 1];
    if (v <= t1) {
      const k = (v - t0) / (t1 - t0);
      return `rgb(${c0.map((c, j) => Math.round(c + (c1[j] - c) * k)).join(',')})`;
    }
  }
  return 'rgb(239,68,68)';
}

function draw() {
  const band = DATA.bands[bandSelect.value];
  if (!band) return;
  const requested = parseInt(document.getElementById('agents').value, 10);
  const nx = Number.isFinite(requested) ? Math.max(8, Math.min(80, requested)) : 32;
  const grid = idwGrid(band, nx);
  const W = canvas.width, H = canvas.height, pad = 44;
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H);
  const plotW = W - pad * 2, plotH = H - pad * 2;
  const ny = grid.y.length;
  const cellW = plotW / (nx - 1), cellH = plotH / (ny - 1);
  for (let r = 0; r < ny; r++) {
    for (let c = 0; c < nx; c++) {
      ctx.fillStyle = colorFor(grid.z[r][c]);
      const x = pad + c * cellW - cellW / 2;
      const y = pad + (ny - 1 - r) * cellH - cellH / 2;
      ctx.fillRect(x, y, cellW + 1, cellH + 1);
    }
  }
  // sample points
  band.points.forEach(p => {
    const px = pad + ((p.x_m - grid.bounds[0]) / (grid.bounds[2] - grid.bounds[0])) * plotW;
    const py = pad + plotH - ((p.y_m - grid.bounds[1]) / (grid.bounds[3] - grid.bounds[1])) * plotH;
    ctx.beginPath(); ctx.arc(px, py, 4, 0, Math.PI * 2);
    ctx.fillStyle = '#0f172a'; ctx.fill(); ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.5; ctx.stroke();
  });
  ctx.strokeStyle = '#94a3b8'; ctx.lineWidth = 1;
  ctx.strokeRect(pad, pad, plotW, plotH);
  ctx.fillStyle = '#334155'; ctx.font = '13px system-ui';
  ctx.fillText('距离 (m) →', pad + plotW / 2 - 36, H - 14);
  ctx.save(); ctx.translate(16, pad + plotH / 2 + 30); ctx.rotate(-Math.PI / 2); ctx.fillText('距离 (m) →', 0, 0); ctx.restore();
  const stats = band.stats;
  document.getElementById('stats').innerHTML = `
    <b>${band.name}</b><br>采样点数：<b>${stats.count}</b><br>
    平均 PPM：<b>${stats.mean_ppm}</b><br>范围：<b>${stats.min_ppm} – ${stats.max_ppm}</b><br>
    网格：<b>${nx} × ${ny}</b>`;
  document.getElementById('caption').textContent = `当前显示：${band.name}，${stats.count} 个采样点参与 IDW 插值。`;
}

function axis(low, high, count) {
  const step = (high - low) / (count - 1);
  return Array.from({ length: count }, (_, i) => low + step * i);
}

// 与 Python 端 build_grid 等价的 IDW：平方反距离权重，重合格点取样本值。
function idwGrid(band, nx) {
  const b = band.grid.bounds;
  const ny = Math.max(2, Math.round(nx * 0.75));
  const xs = axis(b[0], b[2], nx);
  const ys = axis(b[1], b[3], ny);
  const step = Math.min((b[2] - b[0]) / (nx - 1), (b[3] - b[1]) / (ny - 1));
  const floor = Math.max(step * 0.5, 0.01);
  const z = ys.map(y => xs.map(x => {
    let weightSum = 0, valueSum = 0;
    for (const p of band.points) {
      const d = Math.hypot(x - p.x_m, y - p.y_m);
      if (d <= 1e-9) return Math.max(0, Math.min(100, p.occupancy_pct));
      const w = 1 / Math.pow(Math.max(d, floor), 2);
      weightSum += w;
      valueSum += w * Math.max(0, Math.min(100, p.occupancy_pct));
    }
    return valueSum / weightSum;
  }));
  return { x: xs, y: ys, z, bounds: b };
}

bandSelect.addEventListener('change', draw);
document.getElementById('render').addEventListener('click', draw);
draw();
</script>
</body>
</html>
"""
