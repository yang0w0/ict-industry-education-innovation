#!/usr/bin/env python3
"""Generate the RouteCache Gateway architecture figures as PNG and SVG.

Ported from the `materials` repository's `tools/documents/make_report_figures.py`: the
canvas geometry, the drawing helpers and the three audits (glyph coverage,
text layout, connector-through-box) are kept, while **every figure's content is
this project's own contract**, taken from `docs/INTERFACES.md` and
`docs/interfaces/*.md`. The source repository's diagrams described a different
gateway (five scheduling variables `q/p/k/n/λ`, a capacity ledger, a
`configs/optimized.yaml`); none of that was copied.

Every figure is a structural diagram: no measured data is plotted. The
tunable numbers that do appear (scheduling weights, breaker thresholds) are read
at run time from a configuration file of this repository — never hardcoded.

Path policy (iron rule 7): this file contains no drive letter and no user name.
Repository-relative resources are resolved against a project root derived from
``MAAS_GATEWAY_PROJECT_ROOT`` or from this file's own absolute location; any
root supplied from outside the repository must be an absolute path.

Usage (PowerShell)::

    $env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path '<absolute-project-root>').Path
    python tools/documents/make_report_figures.py

Optional environment variables:

``MAAS_GATEWAY_FIGURES_ROOT``
    Absolute output directory.  Defaults to ``<project-root>/assets/figures``.
``MAAS_GATEWAY_CJK_FONT``
    Absolute CJK font file.  Defaults to ``msyh.ttc`` then ``simhei.ttf`` inside
    the system font directory.
``MAAS_GATEWAY_CONFIG_PATH``
    Absolute path to a gateway configuration file.  Defaults to
    ``<project-root>/config/config.dev.yaml``.  The scheduling weights
    (``routing.weights.*``) and the breaker thresholds (``breaker.*``) shown in
    figures 2 and 3 are read from it; a missing key is an error, not a default.
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.ft2font import FT2Font
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle


# --------------------------------------------------------------------------
# absolute path policy
# --------------------------------------------------------------------------

def absolute_path(raw_path: str, label: str) -> Path:
    """Return a resolved absolute path, rejecting empty or relative input."""
    if not raw_path or not str(raw_path).strip():
        raise ValueError(f"{label} must not be empty")
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        raise ValueError(f"{label} must be an absolute path")
    return candidate.resolve()


default_project_root = Path(__file__).resolve().parents[2]
project_root = absolute_path(
    os.environ.get("MAAS_GATEWAY_PROJECT_ROOT", str(default_project_root)),
    "MAAS_GATEWAY_PROJECT_ROOT",
)
if not project_root.is_dir():
    raise NotADirectoryError(f"project root does not exist: {project_root}")

default_output_root = project_root / "assets" / "figures"
output_root = absolute_path(
    os.environ.get("MAAS_GATEWAY_FIGURES_ROOT", str(default_output_root)),
    "MAAS_GATEWAY_FIGURES_ROOT",
)

default_config_path = project_root / "config" / "config.dev.yaml"
config_path = absolute_path(
    os.environ.get("MAAS_GATEWAY_CONFIG_PATH", str(default_config_path)),
    "MAAS_GATEWAY_CONFIG_PATH",
)


def resolve_cjk_font_path() -> Path:
    """Locate the CJK font without embedding a drive letter in this file."""
    candidates: list[Path] = []
    override = os.environ.get("MAAS_GATEWAY_CJK_FONT", "")
    if override.strip():
        candidates.append(absolute_path(override, "MAAS_GATEWAY_CJK_FONT"))
    system_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or ""
    if system_root.strip():
        font_directory = absolute_path(
            str(Path(system_root) / "Fonts"), "system font directory"
        )
        candidates.append(font_directory / "msyh.ttc")
        candidates.append(font_directory / "simhei.ttf")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "no CJK font found; set MAAS_GATEWAY_CJK_FONT to an absolute font path "
        f"(tried: {', '.join(str(c) for c in candidates) or 'nothing'})"
    )


# --------------------------------------------------------------------------
# configuration values (never hardcoded: read from the repository's config)
# --------------------------------------------------------------------------

def read_yaml_scalars(path: Path) -> dict[str, str]:
    """Read dotted ``key: value`` scalars from a YAML subset.

    Only what this script needs: nested mappings of scalars plus block/flow
    mappings (which are kept verbatim as one string). Lists and anchors are not
    interpreted. Kept dependency-free on purpose — PyYAML is not a pinned
    dependency of this repository.
    """
    if not path.is_file():
        raise FileNotFoundError(f"configuration file does not exist: {path}")
    scalars: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$", line.strip())
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        prefix = ".".join(item[1] for item in stack)
        dotted = f"{prefix}.{key}" if prefix else key
        if value == "":
            stack.append((indent, key))
        else:
            scalars[dotted] = value
    return scalars


def need_scalar(scalars: dict[str, str], dotted: str) -> float:
    if dotted not in scalars:
        raise ValueError(f"{config_path} does not define `{dotted}`; the figure cannot state a value it did not read")
    try:
        return float(scalars[dotted])
    except ValueError as exc:  # noqa: TRY003
        raise ValueError(f"{config_path}: `{dotted}` is not numeric: {scalars[dotted]!r}") from exc


CONFIG_SCALARS = read_yaml_scalars(config_path)

# docs/interfaces/routing.md — Weights 字段与默认值；PrefixAffinity 是减项
ROUTER_WEIGHT_KEYS = (
    ("gpu", "routing.weights.gpu"),
    ("concurrency", "routing.weights.concurrency"),
    ("ewma_ttft", "routing.weights.ewma_ttft"),
    ("queue", "routing.weights.queue"),
    ("context_mismatch", "routing.weights.context_mismatch"),
    ("prefix_affinity", "routing.weights.prefix_affinity"),
)
ROUTER_WEIGHTS = {name: need_scalar(CONFIG_SCALARS, dotted) for name, dotted in ROUTER_WEIGHT_KEYS}

# docs/interfaces/registry.md — BreakerConfig
BREAKER_FAILURE_THRESHOLD = need_scalar(CONFIG_SCALARS, "breaker.failure_threshold")
BREAKER_SUCCESS_THRESHOLD = need_scalar(CONFIG_SCALARS, "breaker.success_threshold")
BREAKER_COOLDOWN_MS = need_scalar(CONFIG_SCALARS, "breaker.cooldown_ms")


# --------------------------------------------------------------------------
# canvas geometry and visual language
# --------------------------------------------------------------------------

CANVAS_W = 160.0
CANVAS_H = 90.0
FIGURE_INCHES = (16.0, 9.0)
PT_PER_UNIT = 72.0 * FIGURE_INCHES[0] / CANVAS_W  # 7.2 pt per canvas unit

INK = "#12263F"
PRIMARY = "#1F4E8C"
PRIMARY_DEEP = "#163A69"
PRIMARY_TINT = "#E9F1FA"
PRIMARY_EDGE = "#C3D8F0"
GREY = "#5B6675"
GREY_TINT = "#F3F5F8"
GREY_EDGE = "#C6CFDA"
AMBER = "#A96A08"
AMBER_DEEP = "#8A5606"
AMBER_TINT = "#FCF4E4"
AMBER_EDGE = "#E2C489"
TEAL = "#2A7268"
TEAL_TINT = "#E7F2EF"
RULE = "#D5DCE5"
WHITE = "#FFFFFF"

FOOTER_TEXT = (
    "中国电子杯第三届高校 ICT 产教融合创新大赛 · "
    "赛题七 MaaS 平台智能路由与多级缓存引擎"
)

TITLE_Y = 87.3
SUBTITLE_Y = 82.8
HEAD_RULE_Y = 80.3
FOOT_RULE_Y = 7.0
FOOTER_Y = 3.4

# Registries filled while a figure is built, consumed by the geometry audit.
_BOX_REGISTRY: list[tuple[float, float, float, float]] = []
_SEGMENT_REGISTRY: list[tuple[tuple[float, float], tuple[float, float]]] = []


def reset_registries() -> None:
    _BOX_REGISTRY.clear()
    _SEGMENT_REGISTRY.clear()


def line_height(size: float, factor: float = 1.45) -> float:
    """Height of one text line in canvas units."""
    return size * factor / PT_PER_UNIT


def _em_width(ch: str) -> float:
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.0
    if ch == " ":
        return 0.32
    if ch in "·×÷≠≤≥−—→←↑↓…":
        return 1.0
    if ch in "iljI.,:;'\"|!()[]/":
        return 0.36
    return 0.56


def measure_units(text: str, size: float) -> float:
    return sum(_em_width(c) for c in text) * size / PT_PER_UNIT


def wrap_cjk(text: str, max_units: float | None, size: float) -> list[str]:
    """Greedy wrap that respects CJK breaking and keeps ASCII words intact."""
    if max_units is None or max_units <= 0:
        return text.split("\n")
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if measure_units(paragraph, size) <= max_units:
            lines.append(paragraph)
            continue
        current = ""
        for ch in paragraph:
            if measure_units(current + ch, size) <= max_units or not current:
                current += ch
                continue
            match = re.search(r"[A-Za-z0-9_+\-/.]+$", current)
            if match and re.match(r"[A-Za-z0-9_+\-/.]", ch):
                head = current[: match.start()]
                if head:
                    lines.append(head.rstrip())
                    current = current[match.start():] + ch
                    continue
            lines.append(current.rstrip())
            current = ch
        if current:
            lines.append(current.rstrip())
    return lines


def _expand(entries: list[dict]) -> list[tuple[str, float, str, str]]:
    lines: list[tuple[str, float, str, str]] = []
    for entry in entries:
        size = float(entry.get("size", 9.0))
        if entry.get("wrap"):
            parts = wrap_cjk(entry["t"], float(entry["wrap"]), size)
        else:
            parts = entry["t"].split("\n")
        for part in parts:
            lines.append(
                (part, size, entry.get("weight", "normal"), entry.get("color", INK))
            )
    return lines


def block_height(entries: list[dict], gap: float) -> float:
    lines = _expand(entries)
    return sum(line_height(item[1]) for item in lines) + gap * max(len(lines) - 1, 0)


def new_canvas() -> tuple[plt.Figure, plt.Axes]:
    figure = plt.figure(figsize=FIGURE_INCHES, facecolor=WHITE)
    axes = figure.add_axes([0.0, 0.0, 1.0, 1.0])
    axes.set_xlim(0.0, CANVAS_W)
    axes.set_ylim(0.0, CANVAS_H)
    axes.set_axis_off()
    axes.set_facecolor(WHITE)
    return figure, axes


def add_text(
    axes: plt.Axes,
    x: float,
    y: float,
    text: str,
    *,
    size: float = 9.0,
    weight: str = "normal",
    color: str = INK,
    ha: str = "center",
    va: str = "center",
    zorder: float = 8.0,
    mask: bool = False,
):
    """Draw one text line.  ``mask`` puts an opaque plate behind it (for labels
    that sit on top of a connector)."""
    bbox = None
    if mask:
        bbox = {
            "boxstyle": "round,pad=0.20",
            "facecolor": WHITE,
            "edgecolor": "none",
        }
    artist = axes.text(
        x,
        y,
        text,
        fontsize=size,
        fontweight=weight,
        color=color,
        ha=ha,
        va=va,
        zorder=zorder,
        bbox=bbox,
    )
    return artist


def add_block_center(
    axes: plt.Axes,
    cx: float,
    cy: float,
    entries: list[dict],
    *,
    gap: float = 0.85,
    zorder: float = 8.0,
) -> None:
    lines = _expand(entries)
    heights = [line_height(item[1]) for item in lines]
    total = sum(heights) + gap * max(len(lines) - 1, 0)
    cursor = cy + total / 2.0
    for (text, size, weight, color), height in zip(lines, heights):
        add_text(
            axes,
            cx,
            cursor - height / 2.0,
            text,
            size=size,
            weight=weight,
            color=color,
            ha="center",
            zorder=zorder,
        )
        cursor -= height + gap


def add_block_left(
    axes: plt.Axes,
    x: float,
    cy: float,
    entries: list[dict],
    *,
    gap: float = 0.85,
    zorder: float = 8.0,
) -> None:
    """Left-aligned block, vertically centred on ``cy``."""
    lines = _expand(entries)
    heights = [line_height(item[1]) for item in lines]
    total = sum(heights) + gap * max(len(lines) - 1, 0)
    cursor = cy + total / 2.0
    for (text, size, weight, color), height in zip(lines, heights):
        add_text(
            axes,
            x,
            cursor - height / 2.0,
            text,
            size=size,
            weight=weight,
            color=color,
            ha="left",
            zorder=zorder,
        )
        cursor -= height + gap


def rounded_box(
    axes: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    face: str = "none",
    edge: str = GREY_EDGE,
    lw: float = 1.1,
    radius: float = 1.6,
    linestyle="solid",
    zorder: float = 3.0,
    register: bool = True,
):
    pad = radius
    patch = FancyBboxPatch(
        (x + pad, y + pad),
        max(w - 2.0 * pad, 0.2),
        max(h - 2.0 * pad, 0.2),
        boxstyle=f"round,pad={pad},rounding_size={radius}",
        linewidth=lw,
        edgecolor=edge,
        facecolor=face,
        linestyle=linestyle,
        mutation_aspect=1.0,
        zorder=zorder,
    )
    axes.add_patch(patch)
    if register:
        _BOX_REGISTRY.append((x, y, w, h))
    return patch


def add_arrow(
    axes: plt.Axes,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    color: str = PRIMARY,
    lw: float = 1.5,
    linestyle="solid",
    mutation: float = 11.0,
    zorder: float = 5.0,
):
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle="-|>",
        mutation_scale=mutation,
        linewidth=lw,
        color=color,
        linestyle=linestyle,
        shrinkA=0.0,
        shrinkB=0.0,
        capstyle="butt",
        joinstyle="miter",
        zorder=zorder,
    )
    axes.add_patch(patch)
    _SEGMENT_REGISTRY.append((start, end))
    return patch


def add_route(
    axes: plt.Axes,
    points: list[tuple[float, float]],
    *,
    color: str = PRIMARY,
    lw: float = 1.5,
    linestyle="solid",
    mutation: float = 11.0,
    zorder: float = 5.0,
    head: bool = True,
) -> None:
    """Orthogonal poly-line; the arrowhead sits on the final segment."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    if head and len(points) >= 2:
        axes.plot(
            xs[:-1], ys[:-1], color=color, linewidth=lw, linestyle=linestyle,
            solid_capstyle="butt", solid_joinstyle="miter", zorder=zorder,
        )
        for index in range(len(points) - 2):
            _SEGMENT_REGISTRY.append((points[index], points[index + 1]))
        add_arrow(
            axes, points[-2], points[-1], color=color, lw=lw,
            linestyle=linestyle, mutation=mutation, zorder=zorder,
        )
    else:
        axes.plot(
            xs, ys, color=color, linewidth=lw, linestyle=linestyle,
            solid_capstyle="butt", solid_joinstyle="miter", zorder=zorder,
        )
        for index in range(len(points) - 1):
            _SEGMENT_REGISTRY.append((points[index], points[index + 1]))


def add_junction(axes: plt.Axes, x: float, y: float, *, color: str, r: float = 0.85):
    axes.add_patch(
        Circle((x, y), r, facecolor=color, edgecolor=WHITE, linewidth=0.8, zorder=6)
    )


def add_accent_bar(axes: plt.Axes, x, y, h, *, color: str, w: float = 1.5):
    axes.add_patch(
        Rectangle((x, y), w, h, facecolor=color, edgecolor="none", zorder=4)
    )


def draw_title_block(axes: plt.Axes, title: str, subtitle: str) -> None:
    add_text(axes, 6.0, TITLE_Y, title, size=22.5, weight="bold", color=INK, ha="left")
    add_text(axes, 6.0, SUBTITLE_Y, subtitle, size=11.0, color=GREY, ha="left")
    axes.plot([6.0, 154.0], [HEAD_RULE_Y, HEAD_RULE_Y], color=RULE, lw=1.0, zorder=1)


def draw_source_note(axes: plt.Axes, text: str) -> None:
    """Every structural figure states which contract document it was drawn from."""
    add_text(axes, 154.0, 78.0, text, size=7.0, color=GREY, ha="right")


def draw_footer(axes: plt.Axes, figure_no: int) -> None:
    axes.plot([6.0, 154.0], [FOOT_RULE_Y, FOOT_RULE_Y], color=RULE, lw=0.9, zorder=1)
    add_text(axes, 6.0, FOOTER_Y, FOOTER_TEXT, size=8.0, color=GREY, ha="left")
    add_text(
        axes, 154.0, FOOTER_Y, f"图 {figure_no}",
        size=8.5, weight="bold", color=PRIMARY, ha="right",
    )


# --------------------------------------------------------------------------
# figure 01 — request handling: cache-hit lane vs origin lane
# --------------------------------------------------------------------------

def build_figure_01(axes: plt.Axes) -> None:
    draw_title_block(
        axes,
        "RouteCache Gateway 请求处理链路：缓存命中与回源双路径",
        "鉴权与限流之后分为两条车道：命中由 L1 / L2 回放；未命中经硬过滤、成本评分、准入租约与"
        "SingleFlight 合并后回源，再把完整响应写回 L2 并按条件提升到 L1",
    )
    draw_source_note(axes, "依据 docs/INTERFACES.md「数据流」与 M11 / M8 / M7 接口文档")

    col_x, col_w = 6.0, 18.0
    column = [
        (60.0, 14.0, "客户端", "POST /v1/chat/completions", GREY_TINT, GREY_EDGE),
        (44.0, 12.0, "鉴权 · M11", "业务密钥 → 租户身份", GREY_TINT, GREY_EDGE),
        (28.0, 12.0, "限流 · M10", "租户与全局 QPS / 并发", GREY_TINT, GREY_EDGE),
        (13.0, 12.0, "缓存门控 · M8", "policy.Check 判定可否缓存", PRIMARY_TINT, PRIMARY),
    ]
    for y, h, name, note, face, edge in column:
        rounded_box(axes, col_x, y, col_w, h, face=face, edge=edge)
        add_block_center(
            axes,
            col_x + col_w / 2.0,
            y + h / 2.0,
            [
                {"t": name, "size": 9.4, "weight": "bold", "color": INK},
                {"t": note, "size": 6.5, "color": GREY, "wrap": col_w - 2.4},
            ],
            gap=0.6,
        )
    for y_top, y_bottom in ((60.0, 56.0), (44.0, 40.0), (28.0, 25.0)):
        add_arrow(axes, (col_x + col_w / 2.0, y_top), (col_x + col_w / 2.0, y_bottom))

    # ---- lane 1 : cache hit -------------------------------------------------
    row1_y, row1_h = 60.0, 14.0
    for x, w, name, note in (
        (30.0, 32.0, "L1 进程内缓存 / L2 共享层", "Lookup 返回命中的层与条目"),
        (68.0, 32.0, "直接回放响应字节", "X-Cache-Status: HIT / MERGED"),
    ):
        rounded_box(axes, x, row1_y, w, row1_h, face=PRIMARY_TINT, edge=PRIMARY)
        add_block_center(
            axes,
            x + w / 2.0,
            row1_y + row1_h / 2.0,
            [
                {"t": name, "size": 9.6, "weight": "bold", "color": PRIMARY_DEEP, "wrap": w - 2.4},
                {"t": note, "size": 6.7, "color": GREY, "wrap": w - 2.4},
            ],
            gap=0.7,
        )
    add_arrow(axes, (62.0, 67.0), (68.0, 67.0))
    add_text(axes, 65.0, 70.6, "命中", size=6.8, weight="bold", color=PRIMARY)

    rounded_box(
        axes, 106.0, 61.5, 46.0, 10.5, face=WHITE, edge=PRIMARY,
        lw=1.0, radius=5.0, linestyle=(0, (4, 2)),
    )
    add_block_center(
        axes,
        129.0,
        66.75,
        [
            {"t": "车道 1 · 缓存回放路径", "size": 8.4, "weight": "bold", "color": PRIMARY},
            {"t": "命中不经过任何后端实例，也不产生 token 计费", "size": 6.7, "color": GREY,
             "wrap": 42.0},
        ],
        gap=0.5,
    )

    add_route(
        axes,
        [(84.0, 74.0), (84.0, 77.3), (15.0, 77.3), (15.0, 74.0)],
        color=PRIMARY, lw=1.4, linestyle=(0, (5, 2.4)), mutation=10.0,
    )
    add_text(axes, 50.0, 77.3, "响应回传客户端", size=7.2, color=PRIMARY, mask=True)

    # ---- fork --------------------------------------------------------------
    add_route(
        axes,
        [(col_x + col_w, 23.0), (27.0, 23.0), (27.0, 67.0), (30.0, 67.0)],
        color=PRIMARY, lw=1.5, mutation=11.0,
    )
    add_text(axes, 27.0, 45.0, "命中", size=7.0, weight="bold", color=PRIMARY, mask=True)
    add_arrow(axes, (col_x + col_w, 19.0), (30.0, 19.0))
    add_junction(axes, col_x + col_w, 21.0, color=PRIMARY)

    # ---- lane 2 : origin path (eight stages) -------------------------------
    row2_y, row2_h = 12.0, 14.0
    lane2 = [
        ("指纹未命中", "Lookup MISS 或未启用"),
        ("SingleFlight 合并", "同键在途请求等待复用"),
        ("硬过滤 · 阶段一", "健康 / 熔断 / 模型 / 容量"),
        ("成本评分 · 阶段二", "六因子加权取最低分"),
        ("准入租约 Lease", "预留并发名额，防突发"),
        ("后端实例 · M3", "转发并维持上游连接"),
        ("SSE 流式转发", "逐块回传并估算 TPOT"),
        ("写回 L2 / 条件 L1", "Store：完整响应字节"),
    ]
    box_w, box_gap = 12.25, 4.0
    centres: list[float] = []
    for index, (name, note) in enumerate(lane2):
        x = 30.0 + index * (box_w + box_gap)
        centres.append(x + box_w / 2.0)
        rounded_box(axes, x, row2_y, box_w, row2_h, face=PRIMARY_TINT, edge=PRIMARY)
        add_block_center(
            axes,
            x + box_w / 2.0,
            row2_y + row2_h / 2.0,
            [
                {"t": name, "size": 7.5, "weight": "bold", "color": PRIMARY_DEEP, "wrap": box_w - 1.4},
                {"t": note, "size": 5.8, "color": GREY, "wrap": box_w - 1.4},
            ],
            gap=0.55,
        )
        if index < len(lane2) - 1:
            add_arrow(
                axes,
                (x + box_w, row2_y + row2_h / 2.0),
                (x + box_w + box_gap, row2_y + row2_h / 2.0),
                mutation=9.5,
            )

    rounded_box(
        axes, 30.0, 28.0, 30.0, 12.0, face=WHITE, edge=PRIMARY,
        lw=1.0, radius=5.0, linestyle=(0, (4, 2)),
    )
    add_block_center(
        axes,
        45.0,
        34.0,
        [
            {"t": "车道 2", "size": 8.4, "weight": "bold", "color": PRIMARY},
            {"t": "缓存未命中 / 回源路径", "size": 6.7, "color": GREY},
        ],
        gap=0.5,
    )

    # ---- side box : decision evidence + telemetry --------------------------
    side_x, side_y, side_w, side_h = 64.0, 35.0, 78.0, 18.0
    rounded_box(axes, side_x, side_y, side_w, side_h,
                face=AMBER_TINT, edge=AMBER_EDGE, lw=1.2)
    add_accent_bar(axes, side_x, side_y, side_h, color=AMBER)
    add_block_left(
        axes,
        side_x + 5.0,
        side_y + side_h / 2.0,
        [
            {"t": "旁路证据 · 决策可解释性与可观测性",
             "size": 9.6, "weight": "bold", "color": AMBER_DEEP},
            {"t": "决策侧：Decision.Candidates 与 Decision.Rejected 记录全部候选的打分明细与被过滤原因，"
                  "写入访问日志，是消融实验的数据基础。",
             "size": 7.5, "color": INK, "wrap": side_w - 10.0},
            {"t": "指标侧：M2 记录 requests_total、TTFT / TPOT 直方图、cache_status 与 filter reason 标签；"
                  "M1 输出结构化访问日志。",
             "size": 7.5, "color": INK, "wrap": side_w - 10.0},
            {"t": "回灌侧：请求结果经 OnRequestEnd 更新实例 EWMA 与熔断状态，回到下一轮的硬过滤与成本评分。",
             "size": 7.5, "color": INK, "wrap": side_w - 10.0},
        ],
        gap=0.62,
    )
    add_arrow(axes, (centres[3], row2_y + row2_h), (centres[3], side_y), color=AMBER)
    add_text(axes, centres[3] + 2.8, 30.5, "选点依据", size=7.0,
             color=AMBER_DEEP, ha="left")
    add_arrow(axes, (centres[2], side_y), (centres[2], row2_y + row2_h),
              color=AMBER, linestyle=(0, (4, 2)))
    add_text(axes, centres[2] + 2.8, 30.5, "健康 / 熔断状态", size=7.0,
             color=AMBER_DEEP, ha="left")

    # ---- write-back route from the last stage up into L1 -------------------
    last_x = 30.0 + 7 * (box_w + box_gap) + box_w / 2.0
    add_route(
        axes,
        [(last_x, row2_y + row2_h), (last_x, 56.5), (46.0, 56.5), (46.0, row1_y)],
        color=TEAL, lw=1.5, linestyle=(0, (5, 2.4)), mutation=10.0,
    )
    add_text(axes, last_x, 45.0, "缓存写回", size=7.2, weight="bold",
             color=TEAL, mask=True)

    draw_footer(axes, 1)


# --------------------------------------------------------------------------
# figure 02 — two-stage scheduling and the cost function
# --------------------------------------------------------------------------

def build_figure_02(axes: plt.Axes) -> None:
    weight = ROUTER_WEIGHTS
    positives = [weight["gpu"], weight["concurrency"], weight["ewma_ttft"],
                 weight["queue"], weight["context_mismatch"]]
    formula = (
        f"cost = {weight['gpu']:.2f}·gpu + {weight['concurrency']:.2f}·并发 + "
        f"{weight['ewma_ttft']:.2f}·ttft + {weight['queue']:.2f}·队列 + "
        f"{weight['context_mismatch']:.2f}·上下文 − {weight['prefix_affinity']:.2f}·亲和"
    )
    draw_title_block(
        axes,
        "两阶段调度：硬过滤剔除候选，成本评分取最低分",
        f"{formula}；权重取自 {config_path.name} 的 routing.weights 段。"
        "前缀亲和是唯一的减项（奖励项），正向五项之和恰为 1.0",
    )
    draw_source_note(axes, "依据 docs/interfaces/routing.md；核对 config/config.dev.yaml 的 routing.weights")

    # ---- stage 1 : hard filter --------------------------------------------
    stage1_y, stage1_h = 58.0, 18.0
    rounded_box(axes, 6.0, stage1_y, 148.0, stage1_h,
                face=GREY_TINT, edge=GREY_EDGE, lw=1.1)
    add_accent_bar(axes, 6.0, stage1_y, stage1_h, color=GREY)
    add_text(axes, 11.5, stage1_y + stage1_h - 3.4,
             "阶段一 · 硬过滤：五个原因，任一命中即剔除该实例",
             size=10.4, weight="bold", color=INK, ha="left")
    reasons = [
        ("节点不健康", "ReasonNotHealthy", "主动探测失败"),
        ("熔断已打开", "ReasonBreakerOpen", "连续失败达阈值"),
        ("上下文容量不足", "ReasonContextFull", "需求 / 上限 > 0.90"),
        ("已达并发上限", "ReasonConcurrency", "超过单实例上限"),
        ("模型不在该实例上", "ReasonModelMissing", "拓扑里没有该模型"),
    ]
    chip_w, chip_gap = 27.6, 2.6
    chip_y, chip_h = stage1_y + 1.8, 9.6
    for index, (name, constant, note) in enumerate(reasons):
        x = 11.5 + index * (chip_w + chip_gap)
        rounded_box(axes, x, chip_y, chip_w, chip_h,
                    face=WHITE, edge=GREY_EDGE, lw=1.0, radius=1.2)
        add_block_center(
            axes, x + chip_w / 2.0, chip_y + chip_h / 2.0,
            [
                {"t": name, "size": 8.6, "weight": "bold", "color": INK},
                {"t": constant, "size": 6.2, "color": GREY},
                {"t": note, "size": 6.2, "color": GREY},
            ],
            gap=0.42,
        )

    # ---- stage 2 : scoring band -------------------------------------------
    band_y, band_h = 34.5, 20.0
    rounded_box(axes, 6.0, band_y, 148.0, band_h,
                face=PRIMARY_TINT, edge=PRIMARY_EDGE, lw=1.0)
    add_text(axes, 80.0, band_y + band_h - 4.6, formula,
             size=17.0, weight="bold", color=PRIMARY_DEEP)
    add_text(axes, 10.0, band_y + band_h - 9.4,
             "阶段二 · 成本评分：cost 越小越优 → 取最低分；分差小于 tie_epsilon 时用加权随机打散",
             size=9.4, weight="bold", color=PRIMARY, ha="left")
    add_text(axes, 150.0, band_y + band_h - 9.4,
             f"权重来源 {config_path.name} · routing.weights",
             size=7.4, color=GREY, ha="right")

    total_positive = sum(positives)
    bar_x, bar_w, bar_y, bar_h = 14.0, 118.0, band_y + 3.4, 4.4
    cumulative = np.concatenate([[0.0], np.cumsum(positives)]) / total_positive
    bar_labels = [
        f"gpu · {weight['gpu']:.2f}",
        f"并发 · {weight['concurrency']:.2f}",
        f"ttft · {weight['ewma_ttft']:.2f}",
        f"队列 · {weight['queue']:.2f}",
        f"上下文 · {weight['context_mismatch']:.2f}",
    ]
    for index, label in enumerate(bar_labels):
        left = bar_x + float(cumulative[index]) * bar_w
        width = float(cumulative[index + 1] - cumulative[index]) * bar_w
        axes.add_patch(
            Rectangle((left, bar_y), width, bar_h, facecolor=PRIMARY_DEEP,
                      edgecolor=WHITE, linewidth=1.4, zorder=4)
        )
        add_text(axes, left + width / 2.0, bar_y + bar_h / 2.0, label,
                 size=7.6, weight="bold", color=WHITE)
    rounded_box(axes, 134.0, bar_y, 20.0, bar_h,
                face=AMBER_TINT, edge=AMBER, lw=1.2, radius=1.0)
    add_text(axes, 144.0, bar_y + bar_h / 2.0, f"亲和 −{weight['prefix_affinity']:.2f}",
             size=7.6, weight="bold", color=AMBER_DEEP)
    add_text(axes, bar_x, bar_y - 2.4,
             f"正向权重合计 {total_positive:.2f}（Weights.Sum() 不含亲和项，用于把成本归一化到 0~1）",
             size=7.0, color=GREY, ha="left")
    add_text(axes, 143.0, bar_y - 2.4, "亲和为唯一减项", size=7.0, color=AMBER_DEEP, ha="right")

    # ---- factor cards ------------------------------------------------------
    cards = [
        ("gpu", f"{weight['gpu']:.2f}", "实例 GPU 水位", "0~1，越高越差", PRIMARY, PRIMARY_TINT),
        ("并发", f"{weight['concurrency']:.2f}", "网关侧在途占比", "权威值，始终有效", PRIMARY, PRIMARY_TINT),
        ("ttft", f"{weight['ewma_ttft']:.2f}", "近期首 Token 延迟", "EWMA，无样本时用集群中位数", PRIMARY, PRIMARY_TINT),
        ("队列", f"{weight['queue']:.2f}", "后端排队深度", "归一化上界 queue_normalize", PRIMARY, PRIMARY_TINT),
        ("上下文", f"{weight['context_mismatch']:.2f}", "上下文不匹配度", "区分容量浪费与逼近上限", PRIMARY, PRIMARY_TINT),
        ("亲和", f"−{weight['prefix_affinity']:.2f}", "前缀亲和奖励", "0~1，经负载门控缩放", AMBER, AMBER_TINT),
    ]
    card_y, card_h = 15.5, 16.5
    card_w, card_gap = 22.4, 3.0
    for index, (symbol, value, name, note, accent, tint) in enumerate(cards):
        x = 6.0 + index * (card_w + card_gap)
        rounded_box(axes, x, card_y, card_w, card_h, face=tint, edge=accent, lw=1.1)
        cx = x + card_w / 2.0
        add_text(axes, cx, card_y + 12.4, symbol, size=13.5, weight="bold", color=accent)
        add_text(axes, cx, card_y + 8.6, name, size=8.2, weight="bold", color=INK)
        add_block_center(
            axes, cx, card_y + 4.4,
            [
                {"t": note, "size": 6.4, "color": GREY, "wrap": card_w - 3.0},
                {"t": f"权重 {value}", "size": 6.8, "weight": "bold", "color": accent},
            ],
            gap=0.6,
        )

    # ---- two errors must stay separate ------------------------------------
    caution_y, caution_h = 6.9, 5.6
    rounded_box(axes, 6.0, caution_y, 148.0, caution_h,
                face=AMBER_TINT, edge=AMBER_EDGE, lw=1.1)
    add_accent_bar(axes, 6.0, caution_y, caution_h, color=AMBER)
    add_block_left(
        axes, 11.5, caution_y + caution_h / 2.0,
        [
            {"t": "两个错误码必须分开（合并会把过载报成故障）",
             "size": 8.4, "weight": "bold", "color": AMBER_DEEP},
            {"t": "ErrNoEndpoint（全部不健康 / 熔断 / 模型缺失）→ 502；"
                  "ErrAllAtCapacity（只是忙）→ 503 / 429 + Retry-After。"
                  "把过载记成 502，客户端会当成硬失败，而实际情况是「稍后重试即可成功」。",
             "size": 6.8, "color": INK, "wrap": 138.0},
        ],
        gap=0.35,
    )

    draw_footer(axes, 2)


# --------------------------------------------------------------------------
# figure 03 — admission lease and breaker state machine
# --------------------------------------------------------------------------

def build_figure_03(axes: plt.Axes) -> None:
    draw_title_block(
        axes,
        "准入租约与熔断状态机：只在确认证据下改变状态",
        "上半：Pick 返回的 Lease 必须配对 Commit / Cancel，防突发且幂等；"
        "下半：实例熔断三态由被动失败与主动探测共同驱动",
    )
    draw_source_note(axes, "依据 docs/interfaces/routing.md 的 Lease 与 registry.md 的 BreakerConfig")

    # ---- lease lifecycle ---------------------------------------------------
    lease_y, lease_h = 48.5, 24.0
    rounded_box(axes, 6.0, lease_y, 148.0, lease_h,
                face=PRIMARY_TINT, edge=PRIMARY_EDGE, lw=1.0, register=False)
    add_text(axes, 11.5, lease_y + lease_h - 3.6,
             "准入租约 Lease：派发预留的生命周期（防「两个请求同时看到并发 = 0」）",
             size=10.2, weight="bold", color=PRIMARY_DEEP, ha="left")

    lease_steps = [
        ("Pick 成功", "预留 +1，返回 *Lease", PRIMARY, PRIMARY_TINT),
        ("RESERVED", "名额已占，尚未派发", PRIMARY, WHITE),
        ("Commit()", "预留转为正式在途", TEAL, TEAL_TINT),
        ("Cancel()", "取消派发，归还预留", AMBER, AMBER_TINT),
        ("实例在途 −1", "请求结束时释放名额", GREY, GREY_TINT),
    ]
    step_w, step_gap = 25.0, 5.75
    step_y, step_h = lease_y + 3.0, 12.2
    centres = []
    for index, (name, note, accent, tint) in enumerate(lease_steps):
        x = 8.5 + index * (step_w + step_gap)
        centres.append(x + step_w / 2.0)
        rounded_box(axes, x, step_y, step_w, step_h, face=tint, edge=accent, lw=1.1)
        add_block_center(
            axes, x + step_w / 2.0, step_y + step_h / 2.0,
            [
                {"t": name, "size": 9.6, "weight": "bold", "color": accent},
                {"t": note, "size": 6.8, "color": GREY, "wrap": step_w - 3.0},
            ],
            gap=0.6,
        )
        if index < len(lease_steps) - 1:
            add_arrow(axes, (x + step_w, step_y + step_h / 2.0),
                      (x + step_w + step_gap, step_y + step_h / 2.0), mutation=9.5)
    add_text(axes, 80.0, step_y - 1.6,
             "契约：Pick 成功返回的 Lease 必须在同一条路径上 Commit 或 Cancel —— 不释放会永久占住一个并发名额；"
             "两者幂等，Commit 之后再 Cancel 不会再减计数",
             size=7.2, color=INK)

    # ---- breaker state machine --------------------------------------------
    br_y, br_h = 17.0, 28.5
    rounded_box(axes, 6.0, br_y, 148.0, br_h,
                face=GREY_TINT, edge=GREY_EDGE, lw=1.0, register=False)
    add_text(axes, 11.5, br_y + br_h - 3.6,
             f"熔断三态（阈值取自 {config_path.name} 的 breaker 段：失败 "
             f"{BREAKER_FAILURE_THRESHOLD:.0f} 次 / 成功 {BREAKER_SUCCESS_THRESHOLD:.0f} 次 / 冷却 "
             f"{BREAKER_COOLDOWN_MS / 1000:.0f}s）",
             size=10.2, weight="bold", color=INK, ha="left")

    states = [
        ("Closed", "正常放行", "连续失败累计到阈值即打开", TEAL, TEAL_TINT),
        ("Open", "直接拒绝", "冷却期内不进候选集合", AMBER, AMBER_TINT),
        ("HalfOpen", "只放少量探测", "连续成功到阈值才真正关闭", PRIMARY, PRIMARY_TINT),
    ]
    state_w, state_h = 38.0, 12.2
    state_y = br_y + 4.4
    state_xs = [10.0, 61.0, 112.0]
    for x, (name, note, detail, accent, tint) in zip(state_xs, states):
        rounded_box(axes, x, state_y, state_w, state_h, face=tint, edge=accent, lw=1.2)
        add_block_center(
            axes, x + state_w / 2.0, state_y + state_h / 2.0,
            [
                {"t": name, "size": 12.0, "weight": "bold", "color": accent},
                {"t": note, "size": 7.4, "color": INK},
                {"t": detail, "size": 6.4, "color": GREY, "wrap": state_w - 3.0},
            ],
            gap=0.40,
        )
    mid_y = state_y + state_h / 2.0
    add_arrow(axes, (48.0, mid_y), (61.0, mid_y), color=AMBER)
    add_text(axes, 54.5, mid_y + 2.3, "失败达阈值", size=6.7, weight="bold", color=AMBER)
    add_arrow(axes, (99.0, mid_y), (112.0, mid_y), color=PRIMARY)
    add_text(axes, 105.5, mid_y + 2.3, "冷却期满", size=6.7, weight="bold", color=PRIMARY)
    add_route(axes, [(131.0, state_y + state_h), (131.0, state_y + state_h + 3.0),
                     (29.0, state_y + state_h + 3.0), (29.0, state_y + state_h)],
              color=TEAL, lw=1.4, mutation=9.5)
    add_text(axes, 80.0, state_y + state_h + 3.0, "半开期连续成功达阈值 → 重新关闭",
             size=6.7, weight="bold", color=TEAL, mask=True)
    add_text(axes, 80.0, br_y + 1.9,
             "被动判定（业务请求结果）与主动判定（健康探测）都必须有：真实故障往往先体现在错误率上，"
             "此时主动探测还没发现问题。失败的请求永不贡献延迟样本，也不进 EWMA",
             size=6.9, color=INK)

    draw_footer(axes, 3)


# --------------------------------------------------------------------------
# figure 04 — response cache key
# --------------------------------------------------------------------------

def build_figure_04(axes: plt.Axes) -> None:
    draw_title_block(
        axes,
        "响应缓存键：任何一个能改变模型输出的因素都必须进入键",
        "键 = Namespace + \":\" + Hash；各维度先拼成确定性 JSON 再哈希，"
        "命名空间承载租户 / 模型 / 模型版本，切换版本即整体失效",
    )
    draw_source_note(axes, "依据 docs/interfaces/cache.md 的 KeyInput / GenerationParams / Key")

    # ---- key formula band --------------------------------------------------
    band_y, band_h = 60.0, 15.0
    rounded_box(axes, 6.0, band_y, 148.0, band_h,
                face=PRIMARY_TINT, edge=PRIMARY_EDGE, lw=1.0)
    add_text(axes, 80.0, band_y + band_h - 4.8,
             "storage key = Namespace + \":\" + Hash",
             size=17.0, weight="bold", color=PRIMARY_DEEP)
    add_text(axes, 80.0, band_y + band_h - 9.2,
             "Namespace = rc:<tenant|model|revision 的 8 位哈希>:<三者的 8 位哈希>　例如 rc:3f9a1c02:8b7e4d11",
             size=9.2, color=PRIMARY)
    add_text(axes, 80.0, band_y + 2.4,
             "Hash = SHA-256（确定性 JSON）　·　PromptHash 仅基于规范化提示词，供 M9 前缀亲和目录复用",
             size=7.6, color=GREY)

    # ---- key dimensions ----------------------------------------------------
    dims = [
        ("TenantID", "租户身份参与键，跨租户不共享"),
        ("Model", "对外模型名，不是后端实例名"),
        ("ModelRevision", "来自 M0 models[].cache_revision"),
        ("NormalizedMessages", "规范化后的 messages 字节"),
        ("GenerationParams", "生成参数全量进入键"),
        ("Extra", "额外命名空间维度（如上下文规格）"),
    ]
    dim_y, dim_h = 40.0, 16.0
    dim_w, dim_gap = 23.0, 2.0
    for index, (name, note) in enumerate(dims):
        x = 6.0 + index * (dim_w + dim_gap)
        rounded_box(axes, x, dim_y, dim_w, dim_h, face=WHITE, edge=PRIMARY, lw=1.0)
        add_block_center(
            axes, x + dim_w / 2.0, dim_y + dim_h / 2.0,
            [
                {"t": name, "size": 8.6, "weight": "bold", "color": PRIMARY_DEEP,
                 "wrap": dim_w - 3.0},
                {"t": note, "size": 6.5, "color": GREY, "wrap": dim_w - 3.0},
            ],
            gap=0.6,
        )

    # ---- generation params detail -----------------------------------------
    params_y, params_h = 36.0, 2.6
    add_text(axes, 80.0, params_y, 
             "GenerationParams 逐字段进键：temperature · top_p · max_tokens · stop · presence_penalty · "
             "frequency_penalty · seed · tools · response_format · n · extra",
             size=7.4, color=INK)

    # ---- version fence + L3 -------------------------------------------------
    fence_y, fence_h = 16.0, 17.0
    rounded_box(axes, 6.0, fence_y, 72.0, fence_h,
                face=TEAL_TINT, edge=TEAL, lw=1.2)
    add_accent_bar(axes, 6.0, fence_y, fence_h, color=TEAL)
    add_block_left(
        axes, 11.0, fence_y + fence_h / 2.0,
        [
            {"t": "版本一致性闭环", "size": 9.6, "weight": "bold", "color": TEAL},
            {"t": "ActivateModelVersion 定向删除本副本该模型的 L1 条目并安装写入围栏；"
                  "Redis L2 时把同一失效消息发布给其它副本。",
             "size": 7.0, "color": INK, "wrap": 62.0},
            {"t": "切换顺序是「先激活围栏，再发布新的配置视图」，因此旧在途请求即使晚到也会被 "
                  "Store 的版本围栏安全拒绝，不会污染新命名空间。回滚 = 再激活目标旧 revision。",
             "size": 7.0, "color": INK, "wrap": 62.0},
        ],
        gap=0.55,
    )

    rounded_box(axes, 82.0, fence_y, 72.0, fence_h,
                face=AMBER_TINT, edge=AMBER_EDGE, lw=1.2)
    add_accent_bar(axes, 82.0, fence_y, fence_h, color=AMBER)
    add_block_left(
        axes, 87.0, fence_y + fence_h / 2.0,
        [
            {"t": "两条实现约定（影响键的稳定性）", "size": 9.6, "weight": "bold", "color": AMBER_DEEP},
            {"t": "确定性 JSON，不手工拼字符串：手工拼接在字段值含分隔符时会把 "
                  "「a:b」+「c」与「a」+「b:c」撞成同一个键。",
             "size": 7.0, "color": INK, "wrap": 62.0},
            {"t": "空切片与 nil 必须产生相同表示：否则同一请求两次调用会算出不同的键，缓存永远不命中。",
             "size": 7.0, "color": INK, "wrap": 62.0},
        ],
        gap=0.55,
    )

    # ---- the implicit cross-module byte contract ---------------------------
    note_y, note_h = 8.4, 6.0
    rounded_box(axes, 6.0, note_y, 148.0, note_h,
                face=WHITE, edge=PRIMARY, lw=1.0, linestyle=(0, (4, 2)))
    add_block_left(
        axes, 11.0, note_y + note_h / 2.0,
        [
            {"t": "唯一的跨模块隐式字节契约：M9 的 prefix.ExtractPrefix / PrefixTokens 的入参"
                  "必须是 NormalizeMessages 的产物",
             "size": 8.2, "weight": "bold", "color": PRIMARY_DEEP},
            {"t": "M9 不 import M8，因此没有类型系统保证。直接传原始请求体会让同一对话因字段顺序或空白差异"
                  "得到不同哈希 —— 症状是「亲和开了但零收益」，极难定位。",
             "size": 6.9, "color": INK, "wrap": 138.0},
        ],
        gap=0.35,
    )

    draw_footer(axes, 4)


# --------------------------------------------------------------------------
# figure 05 — multilevel cache flow
# --------------------------------------------------------------------------

def build_figure_05(axes: plt.Axes) -> None:
    draw_title_block(
        axes,
        "多级缓存流程：三种命中收益必须分开统计",
        "门控先判定可否缓存；L1 → L2 →（可选 L3 语义）逐级查找；未命中经 SingleFlight 合并后回源，"
        "结果先写 L2，只有通过 TinyLFU 条件准入的条目才提升到 L1",
    )
    draw_source_note(axes, "依据 docs/interfaces/cache.md 的编排器主流程与单飞合并")

    # ---- gate --------------------------------------------------------------
    gate_y, gate_h = 61.0, 14.0
    rounded_box(axes, 6.0, gate_y, 26.0, gate_h, face=GREY_TINT, edge=GREY_EDGE)
    add_block_center(
        axes, 19.0, gate_y + gate_h / 2.0,
        [
            {"t": "请求进入", "size": 10.0, "weight": "bold", "color": INK},
            {"t": "M11 已完成鉴权与限流", "size": 6.8, "color": GREY, "wrap": 22.0},
        ],
        gap=0.7,
    )
    rounded_box(axes, 36.0, gate_y, 34.0, gate_h, face=AMBER_TINT, edge=AMBER, lw=1.2)
    add_block_center(
        axes, 53.0, gate_y + gate_h / 2.0,
        [
            {"t": "可缓存性门控 policy.Check", "size": 9.4, "weight": "bold", "color": AMBER_DEEP,
             "wrap": 30.0},
            {"t": "temperature > 0 · 带 tools · 敏感内容 · 超过 max_cacheable_tokens → 绕过",
             "size": 6.6, "color": GREY, "wrap": 30.0},
        ],
        gap=0.6,
    )
    add_arrow(axes, (32.0, gate_y + gate_h / 2.0), (36.0, gate_y + gate_h / 2.0))

    rounded_box(axes, 74.0, gate_y, 34.0, gate_h, face=WHITE, edge=AMBER, lw=1.0,
                linestyle=(0, (4, 2)))
    add_block_center(
        axes, 91.0, gate_y + gate_h / 2.0,
        [
            {"t": "绕过（BYPASS）", "size": 9.4, "weight": "bold", "color": AMBER_DEEP},
            {"t": "不计入命中：Bypassed 计入 Hits 会让命中率虚高。"
                  "BypassOnly 语义是「只读不写」",
             "size": 6.6, "color": GREY, "wrap": 30.0},
        ],
        gap=0.6,
    )
    add_arrow(axes, (70.0, gate_y + gate_h / 2.0), (74.0, gate_y + gate_h / 2.0),
              color=AMBER)

    # ---- lookup ladder -----------------------------------------------------
    ladder = [
        ("L1 进程内 LRU", "纳秒到微秒级；容量与 TTL 由 config 给出", PRIMARY, PRIMARY_TINT),
        ("L2 跨副本共享", "默认内嵌内存，配 Redis 则切换", PRIMARY, PRIMARY_TINT),
        ("L3 ECHO-32 语义缓存", "可选：精确未命中后才查询；shadow 只记录，enforce 才回放", GREY, GREY_TINT),
    ]
    row_y, row_h = 42.0, 14.0
    box_w, box_gap = 38.0, 6.0
    ladder_centres = []
    for index, (name, note, accent, tint) in enumerate(ladder):
        x = 6.0 + index * (box_w + box_gap)
        ladder_centres.append(x + box_w / 2.0)
        rounded_box(axes, x, row_y, box_w, row_h, face=tint, edge=accent, lw=1.1)
        add_block_center(
            axes, x + box_w / 2.0, row_y + row_h / 2.0,
            [
                {"t": f"Lookup → {name}", "size": 9.2, "weight": "bold", "color": accent,
                 "wrap": box_w - 3.0},
                {"t": note, "size": 6.5, "color": GREY, "wrap": box_w - 4.0},
            ],
            gap=0.6,
        )
        if index < len(ladder) - 1:
            add_arrow(axes, (x + box_w, row_y + row_h / 2.0),
                      (x + box_w + box_gap, row_y + row_h / 2.0), mutation=10.0)
            add_text(axes, x + box_w + box_gap / 2.0, row_y + row_h / 2.0 + 2.6,
                     "未命中", size=6.4, weight="bold", color=GREY)

    add_text(axes, 19.0, row_y + row_h + 2.2,
             "命中即回放 Entry.Value 原始字节（缓存命中路径不解析响应体）",
             size=7.0, color=TEAL, weight="bold")

    # ---- promotion + singleflight ------------------------------------------
    mid_y, mid_h = 27.0, 12.0
    rounded_box(axes, 6.0, mid_y, 72.0, mid_h, face=TEAL_TINT, edge=TEAL, lw=1.1)
    add_accent_bar(axes, 6.0, mid_y, mid_h, color=TEAL)
    add_block_left(
        axes, 11.0, mid_y + mid_h / 2.0,
        [
            {"t": "L2 → L1 条件提升（有界 TinyLFU）", "size": 9.0, "weight": "bold", "color": TEAL},
            {"t": "缓存结果始终先写 L2；L2 命中时只有近期估计频率达到 min_frequency，"
                  "且 L1 未满或不低于 LRU 尾部频率，才复制到 L1。",
             "size": 6.8, "color": INK, "wrap": 62.0},
            {"t": "MultiStore 不自行回填 L1 —— 绕过 Orchestrator 就会绕过频率门槛。",
             "size": 6.8, "color": INK, "wrap": 62.0},
        ],
        gap=0.45,
    )
    rounded_box(axes, 82.0, mid_y, 72.0, mid_h, face=PRIMARY_TINT, edge=PRIMARY, lw=1.1)
    add_accent_bar(axes, 82.0, mid_y, mid_h, color=PRIMARY)
    add_block_left(
        axes, 87.0, mid_y + mid_h / 2.0,
        [
            {"t": "SingleFlight：同键并发只算一次", "size": 9.0, "weight": "bold", "color": PRIMARY_DEEP},
            {"t": "leader 执行后端调用并 Complete / Fail 唤醒等待者；两者原子互斥。"
                  "leader 失败不把错误传播给等待者，等待者回到普通未命中路径自行处理。",
             "size": 6.8, "color": INK, "wrap": 62.0},
            {"t": "回报为 X-Cache-Status: MERGED —— 它是合并收益，不是一次缓存读取。",
             "size": 6.8, "color": INK, "wrap": 62.0},
        ],
        gap=0.45,
    )

    # ---- outcomes ----------------------------------------------------------
    outcomes = [
        ("HIT", "已有完整响应条目并直接回放", TEAL, TEAL_TINT),
        ("MERGED", "同键并发等待领导者结果", PRIMARY, PRIMARY_TINT),
        ("MISS", "回源执行后端推理", GREY, GREY_TINT),
        ("BYPASS", "门控拒绝，不计入命中", AMBER, AMBER_TINT),
    ]
    legend_y, legend_h = 14.5, 9.5
    rounded_box(axes, 6.0, legend_y, 148.0, legend_h,
                face=WHITE, edge=GREY_EDGE, lw=1.0)
    add_text(axes, 11.5, legend_y + legend_h - 3.0,
             "四种去向必须分开报告（docs/interfaces/tooling.md 的决赛缓存口径）",
             size=9.0, weight="bold", color=INK, ha="left")
    cell_w = 35.0
    for index, (code, note, accent, tint) in enumerate(outcomes):
        x = 11.5 + index * (cell_w + 0.8)
        rounded_box(axes, x, legend_y + 1.4, cell_w, 4.4, face=tint, edge=accent,
                    lw=1.0, radius=0.9, register=False)
        add_text(axes, x + cell_w / 2.0, legend_y + 3.6, f"{code} · {note}",
                 size=6.9, weight="bold", color=accent)

    formula_y = 9.0
    add_text(axes, 80.0, formula_y,
             "精确响应缓存命中率 = HIT / (HIT + MERGED + MISS)　｜　"
             "SingleFlight 合并比例 = MERGED / (HIT + MERGED + MISS)　｜　"
             "免后端推理比例 = (HIT + MERGED) / (HIT + MERGED + MISS)",
             size=7.4, color=INK)

    draw_footer(axes, 5)


# --------------------------------------------------------------------------
# audits
# --------------------------------------------------------------------------

def collect_texts(figures: dict[str, plt.Figure]) -> list[str]:
    collected: list[str] = []
    for figure in figures.values():
        for axes in figure.axes:
            for artist in axes.texts:
                collected.append(artist.get_text())
    return collected


def verify_glyph_coverage(font_path: Path, texts: list[str]) -> dict[str, str]:
    ft_font = FT2Font(str(font_path))
    missing: dict[str, str] = {}
    for text in texts:
        for char in text:
            if char in " \t\n":
                continue
            if ft_font.get_char_index(ord(char)) == 0:
                missing.setdefault(char, f"U+{ord(char):04X}")
    return missing


def audit_layout(name: str, figure: plt.Figure, axes: plt.Axes) -> list[str]:
    """Report text that leaves the canvas or collides with other text."""
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    inverse = axes.transData.inverted()
    boxes: list[tuple[str, float, float, float, float]] = []
    for text in axes.texts:
        content = text.get_text()
        if not content.strip():
            continue
        data = text.get_window_extent(renderer=renderer).transformed(inverse)
        boxes.append((content, data.x0, data.y0, data.x1 - data.x0, data.y1 - data.y0))

    issues: list[str] = []
    for content, x0, y0, width, height in boxes:
        if (x0 < 0.4 or y0 < 0.4
                or x0 + width > CANVAS_W - 0.4 or y0 + height > CANVAS_H - 0.4):
            issues.append(
                f"[{name}] 文本超出画布 {content[:22]!r} "
                f"bbox=({x0:.1f},{y0:.1f},{width:.1f}x{height:.1f})"
            )
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            ax0, ay0, aw, ah = boxes[i][1:]
            bx0, by0, bw, bh = boxes[j][1:]
            overlap_w = min(ax0 + aw, bx0 + bw) - max(ax0, bx0)
            overlap_h = min(ay0 + ah, by0 + bh) - max(ay0, by0)
            if overlap_w <= 0 or overlap_h <= 0:
                continue
            ratio = (overlap_w * overlap_h) / max(min(aw * ah, bw * bh), 1e-9)
            if ratio > 0.20:
                issues.append(
                    f"[{name}] 文本重叠 {ratio:.0%} "
                    f"{boxes[i][0][:18]!r} <-> {boxes[j][0][:18]!r}"
                )
    return issues


def _clip_length(p0, p1, box, inset: float = 0.5) -> float:
    """Length of the segment inside the box (Liang-Barsky), box shrunk by inset."""
    x0, y0, w, h = box
    bx0, by0 = x0 + inset, y0 + inset
    bx1, by1 = x0 + w - inset, y0 + h - inset
    if bx1 <= bx0 or by1 <= by0:
        return 0.0
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    low, high = 0.0, 1.0
    for p, q in (
        (-dx, p0[0] - bx0),
        (dx, bx1 - p0[0]),
        (-dy, p0[1] - by0),
        (dy, by1 - p0[1]),
    ):
        if p == 0.0:
            if q < 0.0:
                return 0.0
            continue
        ratio = q / p
        if p < 0.0:
            if ratio > high:
                return 0.0
            low = max(low, ratio)
        else:
            if ratio < low:
                return 0.0
            high = min(high, ratio)
    if high <= low:
        return 0.0
    return (high - low) * ((dx * dx + dy * dy) ** 0.5)


def audit_geometry(name: str) -> list[str]:
    """Detect connector lines cutting through boxes."""
    issues: list[str] = []
    for index, (start, end) in enumerate(_SEGMENT_REGISTRY):
        for box_index, box in enumerate(_BOX_REGISTRY):
            length = _clip_length(start, end, box)
            if length > 0.9:
                issues.append(
                    f"[{name}] 连线穿过方框: 段#{index} "
                    f"{tuple(round(v, 1) for v in start)}->"
                    f"{tuple(round(v, 1) for v in end)} 与 "
                    f"方框#{box_index} {tuple(round(v, 1) for v in box)} "
                    f"重叠 {length:.1f} 单位"
                )
    return issues


def audit_text_inside_boxes(
    name: str,
    figure: plt.Figure,
    axes: plt.Axes,
    boxes: list[tuple[float, float, float, float]],
) -> list[str]:
    """Text partly inside and partly outside a box means it overflows the box."""
    figure.canvas.draw()
    renderer = figure.canvas.get_renderer()
    inverse = axes.transData.inverted()
    issues: list[str] = []
    for text in axes.texts:
        content = text.get_text()
        if not content.strip():
            continue
        data = text.get_window_extent(renderer=renderer).transformed(inverse)
        tx0, ty0, tx1, ty1 = data.x0, data.y0, data.x1, data.y1
        area = max((tx1 - tx0) * (ty1 - ty0), 1e-9)
        for box_index, (bx, by, bw, bh) in enumerate(boxes):
            ox = min(tx1, bx + bw) - max(tx0, bx)
            oy = min(ty1, by + bh) - max(ty0, by)
            if ox <= 0 or oy <= 0:
                continue
            ratio = (ox * oy) / area
            if 0.06 < ratio < 0.94:
                issues.append(
                    f"[{name}] 文本越界 {ratio:.0%} {content[:20]!r} 对方框#{box_index} "
                    f"{tuple(round(v, 1) for v in (bx, by, bw, bh))}"
                )
    return issues


def save_figure(figure: plt.Figure, stem: str) -> list[Path]:
    png_path = output_root / f"{stem}.png"
    svg_path = output_root / f"{stem}.svg"
    figure.savefig(png_path, dpi=200, bbox_inches="tight", pad_inches=0.14,
                   facecolor=WHITE, edgecolor="none")
    figure.savefig(svg_path, format="svg", bbox_inches="tight", pad_inches=0.14,
                   facecolor=WHITE, edgecolor="none")
    return [png_path, svg_path]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover - exotic consoles
        pass

    font_path = resolve_cjk_font_path()
    font_manager.fontManager.addfont(str(font_path))
    family = font_manager.FontProperties(fname=str(font_path)).get_name()

    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["font.sans-serif"] = [
        family, "Microsoft YaHei", "SimHei", "DejaVu Sans",
    ]
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["svg.fonttype"] = "path"
    matplotlib.rcParams["figure.facecolor"] = WHITE
    matplotlib.rcParams["savefig.facecolor"] = WHITE
    matplotlib.rcParams["text.color"] = INK

    builders = [
        ("fig-01-request-paths", build_figure_01),
        ("fig-02-routing-score", build_figure_02),
        ("fig-03-capacity-state-machine", build_figure_03),
        ("fig-04-cache-key", build_figure_04),
        ("fig-05-multilevel-cache-flow", build_figure_05),
    ]

    figures: dict[str, plt.Figure] = {}
    axes_map: dict[str, plt.Axes] = {}
    box_registries: dict[str, list[tuple[float, float, float, float]]] = {}
    geometry_issues: list[str] = []
    for stem, builder in builders:
        reset_registries()
        figure, axes = new_canvas()
        builder(axes)
        geometry_issues.extend(audit_geometry(stem))
        box_registries[stem] = list(_BOX_REGISTRY)
        figures[stem] = figure
        axes_map[stem] = axes

    texts = collect_texts(figures)
    missing = verify_glyph_coverage(font_path, texts)
    if missing:
        detail = ", ".join(f"{char!r} {code}" for char, code in sorted(missing.items()))
        raise RuntimeError(
            f"CJK font {font_path} lacks glyphs used by the figures: {detail}"
        )

    issues: list[str] = list(geometry_issues)
    for stem, _ in builders:
        issues.extend(audit_layout(stem, figures[stem], axes_map[stem]))
        issues.extend(
            audit_text_inside_boxes(
                stem, figures[stem], axes_map[stem], box_registries[stem]
            )
        )

    output_root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for stem, _ in builders:
        written.extend(save_figure(figures[stem], stem))
    for figure in figures.values():
        plt.close(figure)

    print(f"project root : {project_root}")
    print(f"output root  : {output_root}")
    print(f"CJK font     : {font_path} (family={family!r})")
    print(f"config       : {config_path}")
    print("routing 权重 : " + "  ".join(f"{name}={ROUTER_WEIGHTS[name]:.2f}"
                                       for name, _ in ROUTER_WEIGHT_KEYS))
    print(f"breaker      : 失败 {BREAKER_FAILURE_THRESHOLD:.0f} 次 / "
          f"成功 {BREAKER_SUCCESS_THRESHOLD:.0f} 次 / 冷却 {BREAKER_COOLDOWN_MS / 1000:.0f}s")
    print(f"texts audited: {len(texts)}; missing glyphs: {len(missing)}")
    for path in written:
        print(f"  wrote {path} ({path.stat().st_size} bytes)")
    if issues:
        print("layout warnings:")
        for issue in issues:
            print(f"  ! {issue}")
        return 1
    print("layout audit : clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
