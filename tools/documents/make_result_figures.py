#!/usr/bin/env python3
"""Generate the measured-result charts for the RouteCache Gateway report.

Ported from the `materials` repository's `tools/documents/make_result_figures.py`.
The art layer (``configure_font`` / ``style_axes`` / ``audit_figure`` / ``finish``)
is kept verbatim in spirit: every chart states its test conditions, sample size
and units, because the competition requires 图表中标明测试条件、样本与指标单位.

Two things differ from the source repository, on purpose:

1. **Data source.** This project writes raw per-request benchmark rows to the
   artifacts directory (``artifacts/load_<label>.csv``), not to a ``results/``
   directory of pre-aggregated CSVs. Every number in every chart is therefore
   recomputed here from the per-request rows, so the report can always be
   re-derived from the raw data.
2. **Column mapping.** The columns are the ones frozen in
   ``docs/interfaces/tooling.md`` («CSV 输出契约»): ``label``, ``index``,
   ``trace_index``, ``kind``, ``request_id``, ``backend_id``, ``cache_status``,
   ``status_code``, ``ttft_ms``, ``tpot_ms``, ``total_ms``, ``prompt_tokens``,
   ``completion_tokens``, ``error``, ``in_flight``, ``started_at``, ``warmup``,
   ``dispatch_lag_ms``. A chart whose required columns are missing is **skipped
   with a printed reason**; no value is ever invented.

Paths (iron rule 7: no drive letter and no home directory in this file):

  MAAS_GATEWAY_PROJECT_ROOT    optional; must be absolute. Defaults to the repo
                               root derived from this file's own location.
  MAAS_GATEWAY_ARTIFACTS_ROOT  optional; must be absolute. Defaults to
                               ``<project-root>/artifacts``.
  MAAS_GATEWAY_FIGURES_ROOT    optional; must be absolute. Defaults to
                               ``<project-root>/assets/figures``.
  MAAS_GATEWAY_CJK_FONT        optional; absolute CJK font file. Defaults to
                               ``msyh.ttc`` then ``simhei.ttf`` inside the system
                               font directory.

Optional command line (never used for paths):

  --conditions TEXT   Extra sentence appended to every figure's condition line,
                      e.g. the loadgen/mock parameters actually in effect.
"""
from __future__ import annotations

import csv
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import unicodedata

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.ft2font import FT2Font  # noqa: E402

# --------------------------------------------------------------------------- paths


def require_absolute(raw: str, label: str) -> Path:
    """Return a resolved absolute path, rejecting empty or relative input."""
    if not raw or not str(raw).strip():
        raise SystemExit(f"{label} must be set to an absolute path")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        raise SystemExit(f"{label} must be an absolute path, got: {raw}")
    return candidate.resolve()


def resolve_root(raw: str | None, label: str, default: Path) -> Path:
    return require_absolute(raw, label) if raw else default.resolve()


PROJECT_ROOT = resolve_root(
    os.environ.get("MAAS_GATEWAY_PROJECT_ROOT"),
    "MAAS_GATEWAY_PROJECT_ROOT",
    Path(__file__).resolve().parents[2],
)
ARTIFACTS_ROOT = resolve_root(
    os.environ.get("MAAS_GATEWAY_ARTIFACTS_ROOT"),
    "MAAS_GATEWAY_ARTIFACTS_ROOT",
    PROJECT_ROOT / "artifacts",
)
FIGURES_ROOT = resolve_root(
    os.environ.get("MAAS_GATEWAY_FIGURES_ROOT"),
    "MAAS_GATEWAY_FIGURES_ROOT",
    PROJECT_ROOT / "assets" / "figures",
)


def system_font_dir() -> Path | None:
    """Locate the OS font directory without hardcoding a drive letter."""
    root = os.environ.get("SystemRoot") or os.environ.get("WINDIR")
    if not root:
        return None
    candidate = Path(root)
    if not candidate.is_absolute():
        return None
    return candidate / "Fonts"


FONT_DIR = system_font_dir()
FONT_CANDIDATES = [
    os.environ.get("MAAS_GATEWAY_CJK_FONT", ""),
    str(FONT_DIR / "msyh.ttc") if FONT_DIR else "",
    str(FONT_DIR / "simhei.ttf") if FONT_DIR else "",
]

# --------------------------------------------------------------------------- style

INK = "#1F2A37"
MUTED = "#61708B"
GRID = "#E3E8EF"
PANEL = "#F7F9FC"

COLOR = {
    "direct": "#8A97A8",
    "baseline": "#E8A33D",
    "optimized": "#2F6FED",
    "semantic": "#7C5CFF",
    "hit": "#2AA198",
    "merged": "#2FC7B4",
    "miss": "#8A97A8",
    "bypass": "#C0392B",
    "accent": "#C0392B",
    "teal": "#2FC7B4",
    "purple": "#7C5CFF",
}

# label -> (Chinese display name, colour key). Labels are chosen by the operator
# running the load generator; anything unknown is displayed by its raw label so
# this table can never silently relabel a run.
RUN_LABELS: dict[str, tuple[str, str]] = {
    "a-direct": ("A 直连后端（无网关）", "direct"),
    "b-baseline": ("B 网关基线：轮询 · 无缓存 · 无亲和", "baseline"),
    "c-optimized": ("C 优化网关：动态路由 + L1/L2 + 亲和", "optimized"),
    "c-semantic": ("C 语义改写：精确缓存必不命中", "semantic"),
}

# Values actually observed in the `cache_status` column of this project's
# loadgen output (docs/interfaces/tooling.md: it comes from X-Cache-Status):
# HIT / MISS / MERGED / BYPASS from the gateway, `DISABLED` when the cache is
# switched off in configuration, and an empty value when the request bypassed the
# gateway entirely (direct-to-backend run, no X-Cache-Status header).
CACHE_STATUS_ORDER = ["HIT", "MERGED", "MISS", "BYPASS", "DISABLED", "NONE"]
CACHE_STATUS_LABEL = {
    "HIT": "响应缓存命中 HIT",
    "MERGED": "SingleFlight 合并 MERGED",
    "MISS": "未命中（回源）MISS",
    "BYPASS": "门控绕过 BYPASS",
    "DISABLED": "缓存未启用 DISABLED",
    "NONE": "无缓存头 NONE（直连后端）",
}
CACHE_STATUS_COLOR = {
    "HIT": COLOR["hit"],
    "MERGED": COLOR["merged"],
    "MISS": COLOR["miss"],
    "BYPASS": COLOR["bypass"],
    "DISABLED": COLOR["baseline"],
    "NONE": COLOR["direct"],
}
# Column width of `backend_id` when the request carries no instance label: the
# direct-to-backend run has no gateway response header, and a request served from
# cache never reached an instance at all.
NO_BACKEND = "-"
NO_BACKEND_LABEL = "无实例标注（直连 / 缓存命中）"

FOOTER = "中国电子杯第三届高校 ICT 产教融合创新大赛 · 赛题七 MaaS 平台智能路由与多级缓存引擎"

# Every figure re-derives its own sample size from the raw CSV; this line only
# carries the facts that the CSV does not contain.
DEFAULT_CONDITIONS = (
    "测试条件：Mock 仿真集群（vLLM 风格）· 开环定速 · 同请求集与生成参数 · "
    "TTFT / TPOT 取自流式请求"
)

AUDIT_PROBLEMS: list[str] = []
_GLYPH_FONT = None


def configure_font() -> str:
    global _GLYPH_FONT
    for candidate in FONT_CANDIDATES:
        if candidate and Path(candidate).exists():
            font_manager.fontManager.addfont(candidate)
            family = font_manager.FontProperties(fname=candidate).get_name()
            plt.rcParams["font.sans-serif"] = [family, "DejaVu Sans"]
            plt.rcParams["font.family"] = "sans-serif"
            plt.rcParams["axes.unicode_minus"] = False
            plt.rcParams["figure.dpi"] = 200
            _GLYPH_FONT = FT2Font(candidate)
            return f"{candidate} (family={family!r})"
    raise SystemExit("no CJK font found; set MAAS_GATEWAY_CJK_FONT to an absolute font path")


def style_axes(ax, ylabel=None, xlabel=None, grid_axis="y"):
    ax.set_facecolor(PANEL)
    ax.grid(True, axis=grid_axis, color=GRID, linewidth=0.9, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9.5)
    if ylabel:
        ax.set_ylabel(ylabel, color=INK, fontsize=10.5)
    if xlabel:
        ax.set_xlabel(xlabel, color=INK, fontsize=10.5)


def audit_figure(fig, name: str):
    """Machine-check the layout, since a chart nobody can see is a chart nobody
    can trust: every authored string must be renderable by the CJK font, inside
    the canvas, and not overlapping another string."""
    from matplotlib.text import Text

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    width, height = fig.canvas.get_width_height()

    # Tick labels are positioned by matplotlib itself and are known-good; audit
    # only the strings this script authors (titles, notes, footers, bar labels).
    managed = set()
    for ax in fig.axes:
        for label in list(ax.get_xticklabels()) + list(ax.get_yticklabels()):
            managed.add(id(label))
        managed.add(id(ax.xaxis.get_offset_text()))
        managed.add(id(ax.yaxis.get_offset_text()))

    boxes = []
    obstacles = []
    for text in fig.findobj(Text):
        content = text.get_text()
        if not content.strip():
            continue
        try:
            box = text.get_window_extent(renderer=renderer)
        except Exception:  # noqa: BLE001 - a text that cannot be measured is reported below
            continue
        if box.width <= 0 or box.height <= 0:
            continue
        if id(text) in managed:
            # Tick labels are laid out by matplotlib, but they are still solid
            # obstacles: an axis label of a neighbouring panel can collide with
            # them without any two authored strings overlapping.
            attached = getattr(text, "axes", None) is not None
            if attached and text.get_visible() and box.width > 2 and box.height > 2:
                obstacles.append((content, box))
            continue
        missing = [ch for ch in content if ch.strip() and _GLYPH_FONT.get_char_index(ord(ch)) == 0]
        if missing:
            AUDIT_PROBLEMS.append(f"{name}: missing glyphs {sorted(set(missing))} in {content[:40]!r}")
        if box.x0 < -1 or box.y0 < -1 or box.x1 > width + 1 or box.y1 > height + 1:
            AUDIT_PROBLEMS.append(
                f"{name}: text outside canvas {content[:32]!r} bbox=({box.x0:.0f},{box.y0:.0f},"
                f"{box.x1:.0f},{box.y1:.0f}) canvas=({width},{height})")
        boxes.append((content, box))

    def overlap_ratio(a, b):
        ox = min(a.x1, b.x1) - max(a.x0, b.x0)
        oy = min(a.y1, b.y1) - max(a.y0, b.y0)
        if ox <= 0 or oy <= 0:
            return 0.0
        smaller = min(a.width * a.height, b.width * b.height)
        return (ox * oy) / smaller if smaller > 0 else 0.0

    for content, box in boxes:
        for other, obox in obstacles:
            if overlap_ratio(box, obox) > 0.20:
                AUDIT_PROBLEMS.append(
                    f"{name}: authored text {content[:28]!r} overlaps an axis tick label {other[:18]!r}")
                break

    # matplotlib keeps detached tick-label objects from earlier set_*ticklabels
    # calls at the default position, so several of them report an identical
    # bbox. Those are not rendered; drop any bbox shared by distinct strings.
    by_box: dict[tuple, set] = {}
    for content, box in list(boxes) + list(obstacles):
        key = (round(box.x0), round(box.y0), round(box.x1), round(box.y1))
        by_box.setdefault(key, set()).add(content)
    ambiguous = {key for key, contents in by_box.items() if len(contents) > 1}

    def usable(item):
        box = item[1]
        return (round(box.x0), round(box.y0), round(box.x1), round(box.y1)) not in ambiguous

    boxes = [item for item in boxes if usable(item)]
    obstacles = [item for item in obstacles if usable(item)]

    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            ox = min(a.x1, b.x1) - max(a.x0, b.x0)
            oy = min(a.y1, b.y1) - max(a.y0, b.y0)
            if ox <= 0 or oy <= 0:
                continue
            smaller = min(a.width * a.height, b.width * b.height)
            if smaller > 0 and (ox * oy) / smaller > 0.20:
                AUDIT_PROBLEMS.append(
                    f"{name}: text overlap {boxes[i][0][:26]!r} × {boxes[j][0][:26]!r} "
                    f"({(ox*oy)/smaller*100:.0f}%)")


CONDITIONS_EXTRA = ""

# The condition line is wrapped to the canvas width and must fit in two lines;
# anything longer is dropped rather than pushed under the footer.
CONDITION_LINE_Y = 0.088
CONDITION_LINE_STEP = 0.024
FOOTER_LINE_Y = 0.018
MAX_CONDITION_LINES = 3


def _footer_em_width(ch: str) -> float:
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.0
    if ch == " ":
        return 0.5
    if ch in "iljI.,:;'\"|!()[]/":
        return 0.36
    return 0.62


def wrap_condition_line(text: str, width_inches: float, fontsize: float) -> list[str]:
    """Greedy wrap of the footer text to the figure width, in em units.

    The budget carries a safety factor: an underestimate would silently push the
    condition line onto a fourth row, under the footer.
    """
    budget = max((width_inches - 0.26) / (fontsize / 72.0) * 0.94, 20.0)
    lines: list[str] = []
    current = ""
    used = 0.0
    for ch in text:
        width = _footer_em_width(ch)
        if used + width > budget and current:
            lines.append(current.rstrip())
            current, used = ch, width
            continue
        current += ch
        used += width
    if current.strip():
        lines.append(current.rstrip())
    return lines or [""]


def finish(fig, path: Path, title: str, subtitle: str, extra_footer: str = "", conditions: str = ""):
    fig.text(0.012, 0.965, title, fontsize=15.5, color=INK, weight="bold", va="top")
    fig.text(0.012, 0.918, subtitle, fontsize=10, color=MUTED, va="top")
    base = conditions or DEFAULT_CONDITIONS
    if CONDITIONS_EXTRA:
        base = f"{base}；{CONDITIONS_EXTRA}"
    foot = base if not extra_footer else f"{extra_footer}　|　{base}"
    lines = wrap_condition_line(foot, float(fig.get_size_inches()[0]), 8.0)
    if len(lines) > MAX_CONDITION_LINES:
        print(f"  warning: {path.name} condition line needs {len(lines)} lines; "
              f"{len(lines) - MAX_CONDITION_LINES} dropped. Shorten --conditions.")
        lines = lines[:MAX_CONDITION_LINES]
    y = CONDITION_LINE_Y
    for line in lines:
        fig.text(0.012, y, line, fontsize=8.0, color=MUTED, va="top")
        y -= CONDITION_LINE_STEP
    fig.text(0.012, FOOTER_LINE_Y, FOOTER, fontsize=7.5, color=MUTED, va="top")
    audit_figure(fig, path.name)
    fig.savefig(path.with_suffix(".png"), dpi=200, facecolor="white")
    fig.savefig(path.with_suffix(".svg"), facecolor="white")
    plt.close(fig)
    print(f"  wrote {path.name}.png / .svg")


# --------------------------------------------------------------------------- data

# Columns frozen by docs/interfaces/tooling.md. Missing required columns are a
# hard stop (the contract was broken); missing optional columns only disable the
# charts that need them.
REQUIRED_COLUMNS = ("label", "kind", "backend_id", "cache_status", "status_code", "ttft_ms",
                    "tpot_ms", "total_ms", "completion_tokens", "warmup")
OPTIONAL_COLUMNS = ("started_at", "prompt_tokens", "in_flight", "dispatch_lag_ms", "error")

_TIMESTAMP_TAIL = re.compile(r"^(.*\.\d{6})\d*(.*)$")


def parse_timestamp(raw: str) -> datetime | None:
    """Parse an RFC3339 timestamp; truncate sub-microsecond digits first."""
    text = (raw or "").strip()
    if not text:
        return None
    match = _TIMESTAMP_TAIL.match(text)
    if match:
        text = match.group(1) + match.group(2)
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def to_float(raw: str) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    return float(np.percentile(np.asarray(values, dtype=float), q))


def mean_of(values: list[float]) -> float:
    return float(np.mean(values)) if values else 0.0


@dataclass
class Run:
    """One benchmark run (one CSV file, one label)."""

    label: str
    path: Path
    samples: list[dict] = field(default_factory=list)
    skipped_warmup: int = 0
    bad_status: int = 0

    # filled by analyse()
    n: int = 0
    ok: int = 0
    failed: int = 0
    span_s: float = 0.0
    qps: float = 0.0
    tokens_per_s: float = 0.0
    ttft: dict = field(default_factory=dict)
    tpot: dict = field(default_factory=dict)
    total: dict = field(default_factory=dict)
    ttft_values: list[float] = field(default_factory=list)
    cache_counts: dict = field(default_factory=dict)
    by_cache: dict = field(default_factory=dict)
    by_backend: dict = field(default_factory=dict)
    by_kind: dict = field(default_factory=dict)
    prompt_tokens_mean: float = 0.0
    completion_tokens_mean: float = 0.0
    completion_tokens_sum: float = 0.0
    lag_samples: int = 0
    lag_p95: float = 0.0
    lag_max: float = 0.0

    @property
    def display(self) -> str:
        return RUN_LABELS.get(self.label, (self.label, "optimized"))[0]

    @property
    def color(self) -> str:
        return COLOR[RUN_LABELS.get(self.label, (self.label, "optimized"))[1]]

    @property
    def cacheable_n(self) -> int:
        return sum(self.cache_counts.get(key, 0) for key in ("HIT", "MERGED", "MISS"))

    def cache_share(self, key: str) -> float:
        return self.cache_counts.get(key, 0) / self.n * 100 if self.n else 0.0

    def exact_hit_rate(self) -> float:
        base = self.cacheable_n
        return self.cache_counts.get("HIT", 0) / base * 100 if base else 0.0

    def merged_rate(self) -> float:
        base = self.cacheable_n
        return self.cache_counts.get("MERGED", 0) / base * 100 if base else 0.0

    def offload_rate(self) -> float:
        base = self.cacheable_n
        return (self.cache_counts.get("HIT", 0) + self.cache_counts.get("MERGED", 0)) / base * 100 if base else 0.0


def read_csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [name for name in REQUIRED_COLUMNS if name not in header]
        if missing:
            raise SystemExit(
                f"{path.name} does not match the CSV contract in docs/interfaces/tooling.md; "
                f"missing required columns: {', '.join(missing)}")
        absent_optional = [name for name in OPTIONAL_COLUMNS if name not in header]
        if absent_optional:
            print(f"  note: {path.name} has no optional column(s): {', '.join(absent_optional)}")
        return list(reader)


def analyse(run: Run) -> None:
    usable: list[dict] = []
    for row in run.samples:
        if str(row.get("warmup", "")).strip().lower() in ("true", "1", "yes"):
            run.skipped_warmup += 1
            continue
        usable.append(row)

    run.n = len(usable)
    ttft_values: list[float] = []
    tpot_values: list[float] = []
    total_values: list[float] = []
    prompt_tokens: list[float] = []
    completion_tokens: list[float] = []
    cache_counts: dict[str, int] = {}
    by_cache: dict[str, list[float]] = {}
    by_backend: dict[str, int] = {}
    by_kind: dict[str, dict[str, list[float]]] = {}
    lags: list[float] = []
    starts: list[datetime] = []
    ends: list[datetime] = []

    for row in usable:
        status = str(row.get("status_code", "")).strip()
        error = str(row.get("error", "") or "").strip()
        status_ok = status in ("200", "0", "")
        if not status_ok or error:
            run.bad_status += 1
            continue

        run.ok += 1
        ttft = to_float(row.get("ttft_ms", ""))
        tpot = to_float(row.get("tpot_ms", ""))
        total = to_float(row.get("total_ms", ""))
        if ttft is not None and ttft > 0:
            ttft_values.append(ttft)
        if tpot is not None and tpot > 0:
            tpot_values.append(tpot)
        if total is not None and total > 0:
            total_values.append(total)

        completion = to_float(row.get("completion_tokens", ""))
        if completion is not None:
            completion_tokens.append(completion)
        prompt = to_float(row.get("prompt_tokens", ""))
        if prompt is not None:
            prompt_tokens.append(prompt)
        lag = to_float(row.get("dispatch_lag_ms", ""))
        if lag is not None:
            lags.append(lag)

        status_key = str(row.get("cache_status", "") or "NONE").strip().upper() or "NONE"
        cache_counts[status_key] = cache_counts.get(status_key, 0) + 1
        if ttft is not None and ttft > 0:
            by_cache.setdefault(status_key, []).append(ttft)

        backend = str(row.get("backend_id", "") or "-").strip() or "-"
        by_backend[backend] = by_backend.get(backend, 0) + 1

        kind = str(row.get("kind", "") or "unknown").strip() or "unknown"
        bucket = by_kind.setdefault(kind, {"ttft": [], "tpot": [], "n": []})
        bucket["n"].append(1.0)
        if ttft is not None and ttft > 0:
            bucket["ttft"].append(ttft)
        if tpot is not None and tpot > 0:
            bucket["tpot"].append(tpot)

        started = parse_timestamp(row.get("started_at", ""))
        if started is not None and total is not None:
            starts.append(started)
            ends.append(started + _milliseconds(total))

    run.failed = run.n - run.ok
    run.ttft_values = sorted(ttft_values)
    run.ttft = _summary(ttft_values)
    run.tpot = _summary(tpot_values)
    run.total = _summary(total_values)
    run.cache_counts = cache_counts
    run.by_cache = {key: _summary(values) | {"n": len(values)} for key, values in by_cache.items()}
    run.by_backend = by_backend
    run.by_kind = {key: {"n": len(value["n"]), "ttft": _summary(value["ttft"]),
                         "tpot": _summary(value["tpot"])} for key, value in by_kind.items()}
    run.prompt_tokens_mean = mean_of(prompt_tokens)
    run.completion_tokens_mean = mean_of(completion_tokens)
    run.completion_tokens_sum = float(np.sum(completion_tokens)) if completion_tokens else 0.0
    run.lag_samples = len(lags)
    run.lag_p95 = percentile(lags, 95)
    run.lag_max = max(lags) if lags else 0.0

    if starts and ends:
        run.span_s = (max(ends) - min(starts)).total_seconds()
    if run.span_s > 0:
        run.qps = run.ok / run.span_s
        run.tokens_per_s = run.completion_tokens_sum / run.span_s


def _milliseconds(value: float):
    from datetime import timedelta

    return timedelta(milliseconds=value)


def _summary(values: list[float]) -> dict:
    return {
        "n": len(values),
        "mean": mean_of(values),
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
        "p99": percentile(values, 99),
        "max": max(values) if values else 0.0,
        "sum": float(np.sum(values)) if values else 0.0,
    }


def load_runs() -> list[Run]:
    if not ARTIFACTS_ROOT.is_dir():
        raise SystemExit(f"artifacts directory does not exist: {ARTIFACTS_ROOT}")
    files = sorted(path for path in ARTIFACTS_ROOT.glob("load_*.csv") if path.is_file())
    if not files:
        raise SystemExit(
            f"no raw benchmark CSV found in {ARTIFACTS_ROOT} "
            "(expected load_<label>.csv written by tools/loadgen)")
    runs: dict[str, Run] = {}
    for path in files:
        rows = read_csv_rows(path)
        if not rows:
            print(f"  skip {path.name}: no data rows")
            continue
        label = str(rows[0].get("label", "") or path.stem).strip() or path.stem
        run = runs.setdefault(label, Run(label=label, path=path))
        run.samples.extend(rows)
    for run in runs.values():
        analyse(run)
    return [runs[key] for key in sorted(runs)]


def renderable_runs(runs: list[Run]) -> list[Run]:
    return [run for run in runs if run.n > 0]


def sample_footer(runs: list[Run]) -> str:
    parts = [f"{short_label(run.label)} {run.n}" for run in runs]
    return "样本量 n：" + " · ".join(parts) + "（已排除预热段）"


def short_label(label: str) -> str:
    text = RUN_LABELS.get(label, (label, ""))[0]
    for separator in ("（", "："):
        text = text.split(separator)[0]
    return text


# --------------------------------------------------------------------------- figures


def fig_latency_bars(runs: list[Run], out: Path) -> None:
    """fig-06: per-metric latency quantiles for every run."""
    panels = [
        ("ttft", "TTFT 首字时延（毫秒）", "首 Token 到达时间"),
        ("tpot", "TPOT 每 Token 耗时（毫秒）", "解码阶段单 Token 平均耗时"),
        ("total", "端到端总耗时（毫秒）", "请求从发出到结束"),
    ]
    metrics = [("p50", "P50"), ("p95", "P95"), ("p99", "P99"), ("mean", "平均")]

    fig, axes = plt.subplots(1, 3, figsize=(15.4, 6.3))
    fig.subplots_adjust(left=0.055, right=0.988, top=0.780, bottom=0.230, wspace=0.20)

    x = np.arange(len(metrics))
    width = 0.88 / max(len(runs), 1)
    for ax, (key, ylabel, panel_title) in zip(axes, panels):
        top = 0.0
        for i, run in enumerate(runs):
            stats = getattr(run, key)
            values = [stats.get(name, 0.0) for name, _ in metrics]
            offset = (i - (len(runs) - 1) / 2) * width
            bars = ax.bar(x + offset, values, width, label=f"{run.display}（n={run.n}）",
                          color=run.color, zorder=3, edgecolor="white", linewidth=1.0)
            for bar, value in zip(bars, values):
                ax.annotate(f"{value:.0f}", (bar.get_x() + bar.get_width() / 2, value),
                            textcoords="offset points", xytext=(0, 3), ha="center",
                            fontsize=6.6, color=INK)
            top = max(top, max(values) if values else 0.0)
        ax.set_xticks(x)
        ax.set_xticklabels([label for _, label in metrics], color=INK, fontsize=10)
        ax.set_ylim(0, top * 1.22 if top else 1)
        style_axes(ax, ylabel=ylabel)
        ax.set_title(panel_title, fontsize=11.5, color=INK, pad=8)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=9.0, ncol=2,
               loc="upper left", bbox_to_anchor=(0.055, 0.892))
    finish(fig, out / "fig-06-latency-comparison",
           "各对照面的时延对比：TTFT / TPOT / 总耗时",
           "每个面板给出 P50 / P95 / P99 与平均值；数值越低越好，单位毫秒。"
           "TTFT 与 TPOT 必须分别报告：缓存命中压低 TTFT，但不改变解码速度",
           extra_footer=sample_footer(runs))


def fig_latency_cdf(runs: list[Run], out: Path) -> None:
    """fig-07: TTFT cumulative distribution."""
    fig, ax = plt.subplots(figsize=(11.4, 6.4))
    fig.subplots_adjust(left=0.082, right=0.975, top=0.825, bottom=0.205)

    drew = False
    for run in runs:
        values = np.asarray(run.ttft_values, dtype=float)
        if values.size == 0:
            continue
        cdf = np.arange(1, values.size + 1) / values.size * 100
        ax.plot(values, cdf, color=run.color, linewidth=2.3,
                label=f"{short_label(run.label)}（n={values.size}）")
        drew = True
    if not drew:
        plt.close(fig)
        print("  skip fig-07: no TTFT samples")
        return

    cached = [run for run in runs if run.cache_counts.get("HIT", 0) >= 5]
    reference = None
    if cached:
        reference = min(run.by_cache["HIT"]["p50"] for run in cached if "HIT" in run.by_cache)
        ax.axvline(reference, color=COLOR["hit"], linestyle="--", linewidth=1.2, zorder=2)
        ax.annotate(f"响应缓存命中 HIT 样本 P50 = {reference:.1f} ms",
                    xy=(reference, 20), xycoords="data",
                    xytext=(0.30, 0.30), textcoords="axes fraction",
                    fontsize=9, color=COLOR["hit"], ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=COLOR["hit"], linewidth=1.1))

    ax.set_xscale("log")
    upper = max(float(np.max(run.ttft_values)) for run in runs if run.ttft_values)
    lower = reference * 0.45 if reference else 1.0
    ax.set_xlim(lower, upper * 1.12)
    ax.set_yticks([0, 20, 40, 60, 80, 100])
    ax.set_ylim(0, 102)
    style_axes(ax, ylabel="累计请求占比（%）", xlabel="TTFT 首字时延（毫秒，对数刻度）", grid_axis="both")
    ax.legend(frameon=False, fontsize=10, loc="upper left")
    finish(fig, out / "fig-07-latency-cdf",
           "TTFT 累计分布（CDF）：缓存命中把一部分请求整体移出等待",
           "曲线越靠左越快；同一横坐标上的占比差即该时延预算下的成功比例，"
           "只统计成功返回的流式请求，单位毫秒",
           extra_footer=sample_footer(runs))


def fig_cache_split(runs: list[Run], out: Path) -> None:
    """fig-08: cache-outcome split, kept separate from any single average."""
    fig, axes = plt.subplots(1, 2, figsize=(15.6, 6.6), gridspec_kw={"width_ratios": [1.05, 1.0]})
    fig.subplots_adjust(left=0.255, right=0.985, top=0.815, bottom=0.300, wspace=0.26)

    ax = axes[0]
    entries = []
    for run in runs:
        for status in CACHE_STATUS_ORDER:
            stats = run.by_cache.get(status)
            if not stats or stats["n"] == 0:
                continue
            entries.append((f"{short_label(run.label)} · {CACHE_STATUS_LABEL[status]}",
                            stats["mean"], CACHE_STATUS_COLOR[status], stats["n"]))
    if not entries:
        plt.close(fig)
        print("  skip fig-08: no per-cache-status latency samples")
        return
    labels = [item[0] for item in entries]
    values = [item[1] for item in entries]
    colors = [item[2] for item in entries]
    y = np.arange(len(values))
    bars = ax.barh(y, values, color=colors, zorder=3, edgecolor="white",
                   linewidth=1.1, height=0.62)
    for bar, value, entry in zip(bars, values, entries):
        ax.annotate(f"{value:.1f} ms（n={int(entry[3])}）",
                    (value, bar.get_y() + bar.get_height() / 2),
                    textcoords="offset points", xytext=(5, 0), va="center",
                    fontsize=8.4, color=INK)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.2, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.52)
    style_axes(ax, xlabel="TTFT 首字时延平均值（毫秒）", grid_axis="x")
    ax.set_title("命中、合并、回源、绕过必须分列统计", fontsize=11.5, color=INK, pad=8)

    ax = axes[1]
    y = np.arange(len(runs))
    left = np.zeros(len(runs))
    for status in CACHE_STATUS_ORDER:
        shares = np.array([run.cache_share(status) for run in runs])
        if not shares.any():
            continue
        ax.barh(y, shares, left=left, color=CACHE_STATUS_COLOR[status], zorder=3,
                height=0.5, edgecolor="white", linewidth=1.0,
                label=CACHE_STATUS_LABEL[status])
        for index, share in enumerate(shares):
            if share >= 7:
                ax.annotate(f"{share:.0f}%", (left[index] + share / 2, y[index]), va="center",
                            ha="center", fontsize=9, color="white", weight="bold")
        left = left + shares
    ax.set_yticks(y)
    ax.set_yticklabels([f"{short_label(run.label)}\nn={run.n}" for run in runs], fontsize=8.6, color=INK)
    ax.set_xlim(0, 100)
    ax.invert_yaxis()
    style_axes(ax, xlabel="占本次运行全部样本的比例（%）", grid_axis="x")
    ax.set_title("请求去向构成", fontsize=11.5, color=INK, pad=8)
    ax.legend(frameon=False, fontsize=8.2, loc="lower center", bbox_to_anchor=(0.5, -0.30), ncol=3)

    rates = "；".join(
        f"{short_label(run.label)}：精确命中 {run.exact_hit_rate():.0f}% / 合并 {run.merged_rate():.0f}% / "
        f"免后端 {(run.cache_counts.get('HIT', 0) + run.cache_counts.get('MERGED', 0))}/"
        f"{run.cacheable_n or 0}" for run in runs)
    finish(fig, out / "fig-08-cache-hit-split",
           "缓存命中 / 合并 / 未命中分列对比",
           "只呈现整体平均值会掩盖真实收益：命中请求与回源请求的时延差一个数量级，两者不得混算。"
           "按 docs/interfaces/tooling.md 的口径，HIT 与 MERGED 是两种不同收益，不得相加后再称为「缓存命中率」",
           extra_footer=f"{rates}　|　{sample_footer(runs)}")


def fig_throughput(runs: list[Run], out: Path) -> None:
    """fig-09: completion throughput and generated-token throughput."""
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 6.2))
    fig.subplots_adjust(left=0.072, right=0.985, top=0.815, bottom=0.235, wspace=0.22)

    panels = [
        (axes[0], [run.qps for run in runs], "完成请求数 / 秒", "请求吞吐"),
        (axes[1], [run.tokens_per_s for run in runs], "生成 Token 数 / 秒", "输出吞吐"),
    ]
    for ax, values, unit, title in panels:
        bars = ax.bar(range(len(runs)), values, color=[run.color for run in runs], zorder=3,
                      edgecolor="white", linewidth=1.1, width=0.58)
        for bar, value in zip(bars, values):
            ax.annotate(f"{value:,.1f}", (bar.get_x() + bar.get_width() / 2, value),
                        textcoords="offset points", xytext=(0, 4), ha="center",
                        fontsize=9.4, color=INK, weight="bold")
        ax.set_xticks(range(len(runs)))
        ax.set_xticklabels([f"{short_label(run.label)}\nn={run.n}" for run in runs], fontsize=8.8, color=INK)
        ax.set_ylim(0, max(values) * 1.26 if values else 1)
        style_axes(ax, ylabel=unit)
        ax.set_title(title, fontsize=11.5, color=INK, pad=8)

    span = "，".join(f"{short_label(run.label)} 统计跨度 {run.span_s:.1f}s" for run in runs)
    if any(run.lag_samples for run in runs):
        worst = max(run.lag_max for run in runs)
        span = f"{span}；迟到量（dispatch_lag_ms）最大 {worst:.1f} ms"
    finish(fig, out / "fig-09-throughput",
           "吞吐对比：完成请求与生成 Token",
           "口径：完成请求数 ÷ 本次运行的统计跨度；生成 Token 数 ÷ 同一跨度。"
           "开环定速下各面的目标速率相同，吞吐趋同本身只说明「都没有掉速」；"
           "区分度在时延与回源量（见 fig-06 / fig-07 / fig-11）",
           extra_footer=f"{span}　|　{sample_footer(runs)}")


def fig_prefix_reuse(runs: list[Run], out: Path) -> None:
    """fig-10: repeat vs fresh requests (shared-prefix reuse)."""
    kinds = ["repeat", "new"]
    present = [kind for kind in kinds if any(kind in run.by_kind for run in runs)]
    if not present:
        print("  skip fig-10: the `kind` column carries neither `repeat` nor `new` samples")
        return

    fig, axes = plt.subplots(1, 2, figsize=(13.6, 6.3))
    fig.subplots_adjust(left=0.072, right=0.985, top=0.815, bottom=0.235, wspace=0.22)

    kind_label = {"repeat": "重复请求（可复用前缀）", "new": "随机新请求"}
    kind_color = {"repeat": COLOR["hit"], "new": COLOR["miss"]}

    ax = axes[0]
    x = np.arange(len(runs))
    width = 0.78 / max(len(present), 1)
    top = 0.0
    for index, kind in enumerate(present):
        values = [run.by_kind.get(kind, {}).get("ttft", {}).get("mean", 0.0) for run in runs]
        offset = (index - (len(present) - 1) / 2) * width
        bars = ax.bar(x + offset, values, width, label=kind_label.get(kind, kind),
                      color=kind_color.get(kind, COLOR["miss"]), zorder=3,
                      edgecolor="white", linewidth=1.0)
        for bar, value, run in zip(bars, values, runs):
            count = run.by_kind.get(kind, {}).get("n", 0)
            ax.annotate(f"{value:.0f}\nn={count}", (bar.get_x() + bar.get_width() / 2, value),
                        textcoords="offset points", xytext=(0, 4), ha="center", fontsize=8.4, color=INK)
        top = max(top, max(values) if values else 0.0)
    ax.set_xticks(x)
    ax.set_xticklabels([short_label(run.label) for run in runs], fontsize=8.8, color=INK)
    ax.set_ylim(0, top * 1.30 if top else 1)
    style_axes(ax, ylabel="TTFT 首字时延平均值（毫秒）")
    ax.set_title("TTFT：重复请求 vs 随机新请求", fontsize=11.5, color=INK, pad=8)
    ax.legend(frameon=False, fontsize=9.2, loc="upper left")

    ax = axes[1]
    top = 0.0
    for index, kind in enumerate(present):
        values = [run.by_kind.get(kind, {}).get("tpot", {}).get("mean", 0.0) for run in runs]
        offset = (index - (len(present) - 1) / 2) * width
        bars = ax.bar(x + offset, values, width, label=kind_label.get(kind, kind),
                      color=kind_color.get(kind, COLOR["miss"]), zorder=3,
                      edgecolor="white", linewidth=1.0)
        for bar, value in zip(bars, values):
            ax.annotate(f"{value:.1f}", (bar.get_x() + bar.get_width() / 2, value),
                        textcoords="offset points", xytext=(0, 4), ha="center",
                        fontsize=8.4, color=INK)
        top = max(top, max(values) if values else 0.0)
    ax.set_xticks(x)
    ax.set_xticklabels([short_label(run.label) for run in runs], fontsize=8.8, color=INK)
    ax.set_ylim(0, top * 1.30 if top else 1)
    style_axes(ax, ylabel="TPOT 每 Token 耗时平均值（毫秒）")
    ax.set_title("TPOT：解码速度不因缓存命中而改变", fontsize=11.5, color=INK, pad=8)
    ax.legend(frameon=False, fontsize=9.2, loc="upper left")

    finish(fig, out / "fig-10-prefix-reuse",
           "共享前缀复用：重复请求与随机新请求的 TTFT / TPOT",
           "重复请求来自固定的重复集合、按 repeat-ratio 混入，其历史前缀可被响应缓存或引擎前缀缓存复用；"
           "随机新请求每次不同，只能完整回源。同一图上同时给出 TPOT，避免把 decode 退化误读成亲和收益",
           extra_footer=sample_footer(runs))


def fig_request_fate(runs: list[Run], out: Path) -> None:
    """fig-11: where the requests actually went."""
    if not any(run.by_backend for run in runs):
        print("  skip fig-11: the `backend_id` column is empty for every sample")
        return

    fig, axes = plt.subplots(1, 2, figsize=(14.2, 6.6), gridspec_kw={"width_ratios": [1.10, 1.0]})
    fig.subplots_adjust(left=0.078, right=0.985, top=0.815, bottom=0.290, wspace=0.30)

    ax = axes[0]
    y = np.arange(len(runs))
    left = np.zeros(len(runs))
    for status in CACHE_STATUS_ORDER:
        shares = np.array([run.cache_share(status) for run in runs])
        if not shares.any():
            continue
        ax.barh(y, shares, left=left, color=CACHE_STATUS_COLOR[status], zorder=3,
                height=0.5, edgecolor="white", linewidth=1.0)
        for index, share in enumerate(shares):
            if share >= 8:
                ax.annotate(f"{share:.0f}%", (left[index] + share / 2, y[index]), va="center",
                            ha="center", fontsize=9, color="white", weight="bold")
        left = left + shares
    ax.set_yticks(y)
    ax.set_yticklabels([f"{short_label(run.label)}\nn={run.n}" for run in runs], fontsize=8.6, color=INK)
    ax.set_xlim(0, 100)
    ax.invert_yaxis()
    style_axes(ax, xlabel="请求去向占比（%）", grid_axis="x")
    ax.set_title("请求最终去向", fontsize=11.5, color=INK, pad=8)

    ax = axes[1]
    backend_keys = sorted({name for run in runs for name in run.by_backend if name},
                          key=lambda name: (name == NO_BACKEND, name))
    if not backend_keys:
        ax.axis("off")
        ax.set_title("实例分布：原始数据无 backend_id", fontsize=11.5, color=INK, pad=8)
    else:
        palette = [COLOR["optimized"], COLOR["purple"], COLOR["baseline"],
                   COLOR["accent"], COLOR["direct"]]
        bottom = np.zeros(len(runs))
        palette_index = 0
        for backend in backend_keys:
            shares = np.array([run.by_backend.get(backend, 0) / run.n * 100 if run.n else 0.0
                               for run in runs])
            is_missing = backend == NO_BACKEND
            color = COLOR["teal"] if is_missing else palette[palette_index % len(palette)]
            if not is_missing:
                palette_index += 1
            ax.barh(y, shares, left=bottom, color=color, zorder=3,
                    height=0.5, edgecolor="white", linewidth=1.0,
                    label=NO_BACKEND_LABEL if is_missing else backend)
            for row, share in enumerate(shares):
                if share >= 9:
                    ax.annotate(f"{share:.0f}%", (bottom[row] + share / 2, y[row]), va="center",
                                ha="center", fontsize=9, color="white", weight="bold")
            bottom = bottom + shares
        ax.set_yticks(y)
        ax.set_yticklabels([short_label(run.label) for run in runs], fontsize=8.8, color=INK)
        ax.set_xlim(0, 100)
        ax.invert_yaxis()
        style_axes(ax, xlabel="该去向占全部样本的比例（%）", grid_axis="x")
        ax.set_title("去向按实例拆分（含未到后端的命中）", fontsize=11.5, color=INK, pad=8)
        ax.legend(frameon=False, fontsize=8.6, loc="lower center", bbox_to_anchor=(0.5, -0.30),
                  ncol=min(len(backend_keys), 3))

    finish(fig, out / "fig-11-request-fate",
           "请求去向分解：缓存命中、回源与实例分布",
           "A 面无网关响应头，backend_id 为空（记为「无实例标注」）；缓存命中的重复请求被整体吸收，"
           "实例分布只反映未命中的部分",
           extra_footer=sample_footer(runs))


def fig_scenario_matrix(runs: list[Run], out: Path) -> None:
    """fig-16: scenario matrix (load sweep / fault injection).

    The source repository fed this figure from ``scenarios.csv`` and
    ``scenario_load_sweep.csv`` produced by its fault-injection harness. This
    project's load generator records per-request rows only; it has no fault
    injection column (``status_code`` cannot distinguish an injected backend
    failure from an organic one) and no per-concurrency sweep file. Inventing the
    missing numbers is not an option, so the figure is skipped with a reason.
    """
    print("  skip fig-16-scenario-matrix: no scenario/sweep input is available —")
    print("    tools/loadgen writes per-request rows only (label/index/trace_index/kind/…),")
    print("    with no fault-injection scenario column and no per-concurrency sweep file;")
    print("    drawing this figure would require numbers the raw data does not contain.")


# --------------------------------------------------------------------------- main


def parse_args(argv: list[str]) -> str:
    extra = ""
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--conditions" and index + 1 < len(argv):
            extra = argv[index + 1]
            index += 2
            continue
        raise SystemExit(f"unknown argument: {token} (only --conditions TEXT is accepted)")
    return extra


def main(argv: list[str]) -> int:
    global CONDITIONS_EXTRA
    CONDITIONS_EXTRA = parse_args(argv)

    font_info = configure_font()
    print(f"CJK font      : {font_info}")
    print(f"project root  : {PROJECT_ROOT}")
    print(f"artifacts root: {ARTIFACTS_ROOT}")
    print(f"figures root  : {FIGURES_ROOT}")

    runs = renderable_runs(load_runs())
    if not runs:
        raise SystemExit(f"no usable benchmark rows found in {ARTIFACTS_ROOT}")
    FIGURES_ROOT.mkdir(parents=True, exist_ok=True)

    print("runs:")
    for run in runs:
        print(f"  {run.label:<14} n={run.n:<5} ok={run.ok:<5} fail={run.failed:<4} "
              f"span={run.span_s:.1f}s qps={run.qps:.2f} tokens/s={run.tokens_per_s:.1f} "
              f"cache={run.cache_counts}")
    print("generating charts:")
    fig_latency_bars(runs, FIGURES_ROOT)
    fig_latency_cdf(runs, FIGURES_ROOT)
    fig_cache_split(runs, FIGURES_ROOT)
    fig_throughput(runs, FIGURES_ROOT)
    fig_prefix_reuse(runs, FIGURES_ROOT)
    fig_request_fate(runs, FIGURES_ROOT)
    fig_scenario_matrix(runs, FIGURES_ROOT)

    if AUDIT_PROBLEMS:
        print("\nLAYOUT AUDIT FAILED:")
        for problem in AUDIT_PROBLEMS:
            print(f"  - {problem}")
        return 1
    print("\nlayout audit : clean (no missing glyphs, nothing outside the canvas, no text overlap)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
