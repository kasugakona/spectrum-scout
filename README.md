# Spectrum Scout — 频谱斥候

轻量软件原型：把“采样点（位置 + 频段功率/占用率 + 采集时间）”转换成可复现的**频谱热力图**和离线 HTML 可视化报告。原型用于课程结题展示，后续可接 RTL-SDR / HackRF、ROS2 与激光 SLAM。

## 快速开始

```bash
python -m spectrum_scout.cli generate --out demo_output
python -m spectrum_scout.cli report demo_output/measurements.csv --out report_output
python -m unittest discover -s tests -v
```

生成的 `demo_output/heatmap.html` 可直接用浏览器打开；`demo_output/measurements.csv` 是模拟采集点，`heatmap_data.json` 保存格点与图例数据。`report` 子命令可把任意符合字段规范的 CSV 转成同款热力图报告。

## 功能

- **结构化数据模型**：每条采样包含 `timestamp`、`x_m`、`y_m`、`frequency_mhz`、`power_dbm`、`occupancy_pct`，带字段范围与有限值校验。
- **频段聚合**：按四个预置频段（FM 广播、航空 VHF、UHF 关键、2.4 GHz ISM）筛选采样点，计算该频段在地图上的归一化 PPM 强度（0–100）。
- **IDW 热力插值**：以采样点距离的平方倒数为权重生成规则网格；格点与采样点重合时精确取该点值，输出可复核的 JSON。
- **可视化报告**：在同一页面查看频段切换、采样点、热力网格与频段统计，无外部依赖，离线可用。
- **演示数据生成**：内置一个 20 m × 14 m 房间的确定性虚拟场，15 个空间格点 × 4 频段 × 3 个频点，共 180 条采样（含两个高斯热点）。
- **自动验收**：14 个单元测试覆盖数据校验、频段过滤、IDW 边界、CSV 往返、HTML 生成与 CLI。

## 输入数据示例

```csv
timestamp,x_m,y_m,frequency_mhz,power_dbm,occupancy_pct
2026-12-29T10:00:00+08:00,0,0,433.92,-72,35
2026-12-29T10:00:05+08:00,5,0,433.92,-68,42
```

单位：`x_m`、`y_m` 为米，`frequency_mhz` 为 MHz，`power_dbm` 为 dBm，`occupancy_pct` 为 0–100。

## 方法说明

对每个目标频段，先取落在范围内的采样点；再对规则网格上任意格点 (x, y) 计算：

```
w_i = 1 / max(d_i, d_min) ^ 2
weighted_value = sum(w_i * v_i) / sum(w_i)
```

其中 `v_i` 是该采样点归一化后的频段 PPM 强度，`d_i` 是到采样点的欧氏距离，`d_min` 取 0.5 个网格步长以避免除零。输出用于课程演示与后续算法对照，不替代专业频谱仪校准。

## 目录

```
spectrum_scout/       核心代码（模型、插值、可视化、CLI）
tests/                单元测试
demo_output/          演示数据、JSON 与离线 HTML 报告
docs/assets/          演示截图
README.md             项目说明
LICENSE               MIT
```

## 与课程项目的衔接

本仓库先交付可复现的**频谱数据到可视化链路**，后续迭代可把模拟 CSV 替换为 RTL-SDR / HackRF 采集数据，并把位姿来源接到 ROS2 / LiDAR SLAM 或 GPS；接口保持 CSV / JSON 不变。

## 引用

- IDW 插值：Shepard, D. (1968), *A two-dimensional interpolation function for irregularly-spaced data*. https://doi.org/10.1145/800186.810616
