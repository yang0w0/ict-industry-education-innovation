from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib import ticker

root = Path(__file__).resolve().parent
windows = json.loads((root / "origin-phases.json").read_text(encoding="utf-8"))["windows"]
sweep = [(c, windows[f"c{c}"]) for c in (8, 16, 32) if f"c{c}" in windows]
if len(sweep) != 3:
    raise RuntimeError("C8, C16 and C32 must all be present")

plt.rcParams.update({"font.family": ["Microsoft YaHei", "DejaVu Sans"], "axes.unicode_minus": False})
fig, axes = plt.subplots(1, 2, figsize=(9.8, 4.0), layout="constrained")
fig.suptitle("RouteCache 网关并发曲线 · 引擎预算 2,048 token", fontsize=15, fontweight="bold")
fig.supxlabel("每个窗口 60 秒 · C8 / C16 / C32 在恢复后测量 · 空心点为切换前 C64", fontsize=9)

def prefill(row):
    return row["engine_stages"]["request_prefill_time_seconds"]["mean_ms"]

def origin_rps(row):
    return row["origin_rps_native_timebase"]

for ax, value, heading, color in zip(
    axes, (prefill, origin_rps),
    ("vLLM prefill 均值（ms）", "回源吞吐（请求/s）"),
    ("#155e75", "#315e40"), strict=True
):
    xs = [c for c, _ in sweep]
    ys = [value(row) for _, row in sweep]
    ax.plot(xs, ys, color=color, marker="o", linewidth=2, markersize=7)
    if "b2048" in windows:
        ref = value(windows["b2048"])
        ax.scatter([64], [ref], color=color, facecolors="white", s=60, marker="o", linewidths=1.7)
        xs, ys = xs + [64], ys + [ref]
    for x, y in zip(xs, ys, strict=True):
        ax.annotate(f"{y:.1f}", (x, y), textcoords="offset points", xytext=(0, 8),
                    ha="center", color=color, fontsize=9)
    ax.set_title(heading, loc="left", fontsize=11)
    ax.set_xlabel("网关并发")
    ax.set_xticks(xs)
    ax.set_xlim(4, max(xs)+5)
    ax.margins(y=.23)
    ax.yaxis.set_major_locator(ticker.MaxNLocator(5))
    ax.grid(axis="y", color="#e3e7ea", linewidth=.8)
    for name in ("top", "right"):
        ax.spines[name].set_visible(False)

fig.savefig(root / "concurrency-curve.png", dpi=180, facecolor="white")
