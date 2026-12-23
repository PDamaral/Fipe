"""Ready-made charts for the general analyses (ADR 0006), so they look the same in any MCP
client. Static PNGs on the light surface of the validated reference palette (dataviz
skill): categorical slots in fixed order, text in ink tokens, hairline grid, thin marks
with 4px rounded data-ends, selective direct labels. The structured data always travels
with the chart, standing in for a table view.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
from matplotlib.ticker import FuncFormatter, MaxNLocator

SURFACE = "#ffffff"
INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
BASELINE = "#c2c2c2"
# Categorical slots 1-8 of the reference palette, light mode, in their validated order.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]

WIDTH_PX, HEIGHT_PX, SCALE = 800, 450, 2
BAR_MAX_PX = 24
END_RADIUS_PX = 4
FONT = ["DejaVu Sans"]


def _figure():
    fig, ax = plt.subplots(figsize=(WIDTH_PX / 100, HEIGHT_PX / 100), dpi=100 * SCALE)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASELINE)
    ax.tick_params(colors=INK_SECONDARY, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=1, linestyle="-")
    ax.set_axisbelow(True)
    return fig, ax


def _titles(fig, title: str, subtitle: str) -> None:
    fig.text(0.02, 0.95, title, color=INK, fontsize=13, fontweight="bold", va="top",
             family=FONT)
    fig.text(0.02, 0.885, subtitle, color=INK_SECONDARY, fontsize=9.5, va="top", family=FONT)


# "$" starts math mode in matplotlib text: every R$ is escaped.
CURRENCY = r"R\$"


def _money(value: float, _position=None) -> str:
    """Compact R$ ticks: full under 10,000, K above (one style per axis)."""
    if abs(value) >= 10_000:
        return f"{CURRENCY} {value / 1000:,.0f}K"
    return f"{CURRENCY} {value:,.0f}"


def _full_money(value: float) -> str:
    """Exact amounts for direct labels: a figure finance reads is never rounded to K."""
    return f"{CURRENCY} {value:,.0f}"


def _png(fig) -> dict:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", facecolor=SURFACE)
    plt.close(fig)
    return {"media_type": "image/png", "data": buffer.getvalue()}


def _px_to_data(ax, fig, px_x: float, px_y: float) -> tuple[float, float]:
    """How many data units `px_x` / `px_y` screen pixels (at 1x) span on each axis."""
    fig.canvas.draw()
    bbox = ax.get_window_extent()
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    return (
        px_x * SCALE * (x1 - x0) / bbox.width,
        px_y * SCALE * (y1 - y0) / bbox.height,
    )


def _bar(ax, x0, x1, y0, y1, color, rounded_end: str | None, rx: float, ry: float) -> None:
    """A rectangle with its data-end ('top' or 'right') rounded, square at the baseline."""
    rx = min(rx, abs(x1 - x0) / 2)
    ry = min(ry, abs(y1 - y0) / 2)
    if rounded_end == "top":
        vertices = [(x0, y0), (x0, y1 - ry), (x0, y1), (x0 + rx, y1), (x1 - rx, y1), (x1, y1),
                    (x1, y1 - ry), (x1, y0), (x0, y0)]
        codes = [MplPath.MOVETO, MplPath.LINETO, MplPath.CURVE3, MplPath.CURVE3, MplPath.LINETO,
                 MplPath.CURVE3, MplPath.CURVE3, MplPath.LINETO, MplPath.CLOSEPOLY]
    elif rounded_end == "right":
        vertices = [(x0, y0), (x1 - rx, y0), (x1, y0), (x1, y0 + ry), (x1, y1 - ry), (x1, y1),
                    (x1 - rx, y1), (x0, y1), (x0, y0)]
        codes = [MplPath.MOVETO, MplPath.LINETO, MplPath.CURVE3, MplPath.CURVE3, MplPath.LINETO,
                 MplPath.CURVE3, MplPath.CURVE3, MplPath.LINETO, MplPath.CLOSEPOLY]
    else:
        vertices = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
        codes = [MplPath.MOVETO, MplPath.LINETO, MplPath.LINETO, MplPath.LINETO,
                 MplPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MplPath(vertices, codes), facecolor=color, edgecolor="none"))


def equivalent_annual_cost_curve(
    plate: str, vehicle_class: str, curve: list[tuple[int, float]], economic_life: int,
    lowest: float, age: int,
) -> dict:
    """EAC by years kept, the Economic Life marked, and where the Vehicle is today."""
    fig, ax = _figure()
    fig.subplots_adjust(left=0.1, right=0.96, top=0.78, bottom=0.13)
    _titles(fig, f"Equivalent Annual Cost of {plate} by years kept",
            f"{vehicle_class} · the lowest point is its Economic Life")
    years = [n for n, _ in curve]
    values = [v for _, v in curve]
    ax.plot(years, values, color=SERIES[0], linewidth=2, solid_capstyle="round")
    ax.yaxis.set_major_formatter(FuncFormatter(_money))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_xlabel("Years kept", color=INK_SECONDARY, fontsize=9)
    ax.set_xlim(min(years) - 0.4, max(years) + 0.4)
    span = max(values) - min(values) or 1.0
    ax.set_ylim(min(values) - 0.25 * span, max(values) + 0.12 * span)
    if 1 <= age <= max(years):
        ax.axvline(age, color=BASELINE, linewidth=1, zorder=1)
        ax.text(age, ax.get_ylim()[1], f" today: {age} years old", color=INK_SECONDARY,
                fontsize=8.5, va="top", ha="left")
    ax.scatter([economic_life], [lowest], s=90, color=SERIES[0], edgecolors=SURFACE,
               linewidths=2, zorder=3)
    ax.annotate(f"Economic Life: {economic_life} years\n{CURRENCY} {lowest:,.2f} a year",
                xy=(economic_life, lowest), xytext=(0, -14), textcoords="offset points",
                ha="center", va="top", color=INK, fontsize=9)
    return _png(fig)


def renewal_capital(years: list[tuple[int, float]], cap: float | None) -> dict:
    """Renewal Capital per year of the plan, with the cap when there is one."""
    fig, ax = _figure()
    fig.subplots_adjust(left=0.1, right=0.96, top=0.78, bottom=0.12)
    subtitle = "Net capital to renew the Vehicles in each year"
    _titles(fig, "Renewal Plan: capital per year",
            subtitle + (" · within the capital cap" if cap else ""))
    labels = [y for y, _ in years]
    totals = [t for _, t in years]
    top = max([*totals, cap or 0]) or 1.0
    ax.set_xlim(-0.6, len(labels) - 0.4)
    ax.set_ylim(0, top * 1.18)
    ax.yaxis.set_major_formatter(FuncFormatter(_money))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ax.set_xticks(range(len(labels)), [str(y) for y in labels])
    rx, ry = _px_to_data(ax, fig, END_RADIUS_PX, END_RADIUS_PX)
    width = min(0.6, _px_to_data(ax, fig, BAR_MAX_PX, 0)[0])
    for n, total in enumerate(totals):
        if total > 0:
            _bar(ax, n - width / 2, n + width / 2, 0, total, SERIES[0], "top", rx, ry)
        if total:
            ax.text(n + width / 2 + 0.04, total, f" {_full_money(total)}", ha="left",
                    va="center", color=INK, fontsize=9)
        else:
            ax.text(n, top * 0.02, "no Renewals", ha="center", va="bottom",
                    color=INK_SECONDARY, fontsize=9)
    if cap:
        ax.axhline(cap, color=BASELINE, linewidth=1, zorder=1)
        ax.text(-0.55, cap, f"cap {_full_money(cap)} a year", ha="left", va="bottom",
                color=INK_SECONDARY, fontsize=8.5)
    return _png(fig)


def class_cost_breakdown(
    classes: list[tuple[str, dict[str, float]]], component_labels: dict[str, str]
) -> dict:
    """Average yearly cost per Vehicle-year of each Vehicle Class, split by component."""
    fig, ax = _figure()
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=1, linestyle="-")
    ax.spines["bottom"].set_visible(False)
    ax.spines["left"].set_visible(True)
    ax.spines["left"].set_color(BASELINE)
    rows = max(len(classes), 1)
    fig.subplots_adjust(left=0.17, right=0.9, top=0.66, bottom=0.1)
    _titles(fig, "Cost of ownership by Vehicle Class",
            "Average cost per Vehicle-year, by cost component")
    totals = [sum(parts.values()) for _, parts in classes]
    top = max(totals or [1.0])
    ax.set_xlim(0, top * 1.16)
    ax.set_ylim(-0.6, rows - 0.4)
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(FuncFormatter(_money))
    ax.xaxis.set_major_locator(MaxNLocator(5))
    ax.set_yticks(range(rows), [label for label, _ in classes] or [""])
    ax.tick_params(axis="y", colors=INK, labelsize=9.5)
    rx, ry = _px_to_data(ax, fig, END_RADIUS_PX, END_RADIUS_PX)
    thickness = min(0.6, abs(_px_to_data(ax, fig, 0, BAR_MAX_PX)[1]))
    gap = _px_to_data(ax, fig, 2, 0)[0]
    components = list(component_labels)
    for row, (_, parts) in enumerate(classes):
        start = 0.0
        last = max((n for n, c in enumerate(components) if parts.get(c, 0) > 0), default=-1)
        for n, component in enumerate(components):
            value = parts.get(component, 0.0)
            if value <= 0:
                continue
            end = start + value
            _bar(ax, start, max(start, end - gap), row - thickness / 2, row + thickness / 2,
                 SERIES[n], "right" if n == last else None, rx, abs(ry))
            start = end
        ax.text(start + top * 0.012, row, _full_money(start), va="center", ha="left",
                color=INK, fontsize=9)
    handles = [
        plt.Rectangle((0, 0), 1, 1, facecolor=SERIES[n], edgecolor="none")
        for n in range(len(components))
    ]
    fig.legend(handles, [component_labels[c] for c in components], loc="upper left",
               bbox_to_anchor=(0.02, 0.85), ncol=4, frameon=False, fontsize=8.5,
               labelcolor=INK_SECONDARY, handlelength=1, handleheight=1, columnspacing=1.4)
    return _png(fig)
