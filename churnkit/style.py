"""One consistent look for every chart, in a light and a dark version.

Colours come from a colour-blind-safe palette (checked for the common types of
colour blindness). Every chart is saved twice - ``name.png`` for light pages and
``name-dark.png`` for dark ones - so figures look right in GitHub's light and
dark modes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

from matplotlib import font_manager  # noqa: E402

_WANTED_FONTS = ["Inter", "Segoe UI", "Helvetica Neue", "Arial", "Liberation Sans", "DejaVu Sans"]
_INSTALLED = {f.name for f in font_manager.fontManager.ttflist}
FONT_STACK = [f for f in _WANTED_FONTS if f in _INSTALLED] or ["DejaVu Sans"]

THEMES: dict[str, dict] = {
    "light": {
        "surface": "#ffffff",
        "ink": "#191919",
        "ink2": "#666666",
        "grid": "#e7e7e7",
        "axis": "#c2c2c2",
        "muted": "#cfcfcf",
        "series": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
        # Sequential blue ramp: light (low) -> dark (high).
        "ramp": ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
                 "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"],
    },
    "dark": {
        "surface": "#191919",
        "ink": "#efefef",
        "ink2": "#9c9c9c",
        "grid": "#303030",
        "axis": "#474747",
        "muted": "#4a4a4a",
        "series": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
        # On a dark page low values sink toward the background and high values glow.
        "ramp": ["#0e3d7e", "#0f4a96", "#1757ac", "#1b64be", "#2370cd", "#257de0", "#338ced",
                 "#519ced", "#6aabf1", "#84b9f3", "#9dc8f7", "#b6d5f8", "#cce3fd"],
    },
}

# Figures are drawn at 200 dpi and shown at roughly half size in a README,
# so these pixel sizes are about double the size they appear on screen.
DPI = 200
BAR_PX = 44       # bar thickness (about 22px on screen)
RADIUS_PX = 8     # rounded data-end (about 4px on screen)


def rc_params(t: dict) -> dict:
    return {
        "font.family": "sans-serif",
        "font.sans-serif": FONT_STACK,
        "font.size": 10,
        "figure.facecolor": t["surface"],
        "axes.facecolor": t["surface"],
        "savefig.facecolor": t["surface"],
        "axes.edgecolor": t["axis"],
        "axes.linewidth": 0.6,
        "axes.labelcolor": t["ink2"],
        "axes.labelsize": 9.5,
        "axes.titlecolor": t["ink"],
        "axes.titlesize": 12,
        "axes.titleweight": "semibold",
        "axes.titlelocation": "left",
        "axes.titlepad": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "grid.color": t["grid"],
        "grid.linewidth": 0.6,
        "grid.linestyle": "-",
        "xtick.color": t["axis"],
        "ytick.color": t["axis"],
        "xtick.labelcolor": t["ink2"],
        "ytick.labelcolor": t["ink2"],
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "text.color": t["ink"],
        "legend.frameon": False,
        "legend.labelcolor": t["ink2"],
        "legend.fontsize": 9,
        "lines.linewidth": 1.8,
        "lines.solid_capstyle": "round",
        "lines.solid_joinstyle": "round",
    }


def render(draw: Callable[[dict], plt.Figure], out_dir: Path, name: str) -> dict[str, Path]:
    """Draw a chart in both themes and save ``name.png`` and ``name-dark.png``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for mode, suffix in (("light", ""), ("dark", "-dark")):
        t = THEMES[mode]
        with plt.rc_context(rc_params(t)):
            fig = draw(t)
            path = out_dir / f"{name}{suffix}.png"
            fig.savefig(path, dpi=DPI)
            plt.close(fig)
        paths[mode] = path
    return paths


def freeze_layout(fig: plt.Figure) -> None:
    """Run the layout once, then lock it so pixel-sized marks can be placed exactly."""
    fig.canvas.draw()
    fig.set_layout_engine("none")


def subtitle(ax, text: str, t: dict) -> None:
    ax.text(0, 1.0, text, transform=ax.transAxes, ha="left", va="bottom",
            fontsize=9, color=t["ink2"])


def _data_per_px(ax) -> tuple[float, float]:
    inv = ax.transData.inverted()
    x0, y0 = inv.transform((0, 0))
    x1, y1 = inv.transform((1, 1))
    return abs(x1 - x0), abs(y1 - y0)


def hbars(ax, ys, values, colors, *, base: float = 0.0, bar_px: float = BAR_PX) -> float:
    """Horizontal bars with a rounded data-end and a square baseline end.

    Call after ``freeze_layout``. Returns the bar thickness in data units.
    """
    dx, dy = _data_per_px(ax)
    h = bar_px * dy
    for y, v, c in zip(ys, values, colors):
        width = float(v) - base
        if width == 0:
            continue
        left = base if width > 0 else float(v)
        w = abs(width)
        rx = min(RADIUS_PX * dx, w / 2)
        ry = min(RADIUS_PX * dy, h / 2)
        ax.add_patch(FancyBboxPatch((left, y - h / 2), w, h,
                                    boxstyle=f"round,pad=0,rounding_size={rx}",
                                    mutation_aspect=ry / rx, fc=c, ec="none", lw=0))
        sq = min(w, rx)
        sq_left = base if width > 0 else base - sq
        ax.add_patch(Rectangle((sq_left, y - h / 2), sq, h, fc=c, ec="none", lw=0))
    return h


def vbars(ax, xs, values, colors, *, base: float = 0.0, bar_px: float = BAR_PX) -> float:
    """Vertical columns with a rounded top and a square baseline. Call after ``freeze_layout``."""
    dx, dy = _data_per_px(ax)
    wdt = bar_px * dx
    for x, v, c in zip(xs, values, colors):
        height = float(v) - base
        if height == 0:
            continue
        bottom = base if height > 0 else float(v)
        hh = abs(height)
        rx = min(RADIUS_PX * dx, wdt / 2)
        ry = min(RADIUS_PX * dy, hh / 2)
        ax.add_patch(FancyBboxPatch((x - wdt / 2, bottom), wdt, hh,
                                    boxstyle=f"round,pad=0,rounding_size={rx}",
                                    mutation_aspect=ry / rx, fc=c, ec="none", lw=0))
        sq = min(hh, ry)
        sq_bottom = base if height > 0 else base - sq
        ax.add_patch(Rectangle((x - wdt / 2, sq_bottom), wdt, sq, fc=c, ec="none", lw=0))
    return wdt


def reference_line(ax, value: float, label: str, t: dict, *, orient: str = "v") -> None:
    """Dashed reference line (average, target, break-even) ending in its name and number."""
    kw = dict(color=t["ink2"], lw=1.1, ls=(0, (6, 4)), zorder=1.5)
    if orient == "v":
        ax.axvline(value, **kw)
        ax.annotate(label, (value, 1.0), xycoords=("data", "axes fraction"),
                    xytext=(4, 2), textcoords="offset points", ha="left", va="bottom",
                    fontsize=8.5, color=t["ink2"])
    else:
        ax.axhline(value, **kw)
        ax.annotate(label, (1.0, value), xycoords=("axes fraction", "data"),
                    xytext=(0, 3), textcoords="offset points", ha="right", va="bottom",
                    fontsize=8.5, color=t["ink2"])


def text_on(fill_hex: str) -> str:
    """White or near-black text for a label placed inside a coloured fill."""
    r, g, b = to_rgb(fill_hex)

    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
    return "#0b0b0b" if lum > 0.35 else "#ffffff"


def money(x: float, currency: str = "", decimals: int = 1) -> str:
    """Compact money label: 1,284 / 12.9K / 4.2M."""
    sign = "-" if x < 0 else ""
    a = abs(x)
    if a >= 1e9:
        s = f"{a / 1e9:.{decimals}f}B"
    elif a >= 1e6:
        s = f"{a / 1e6:.{decimals}f}M"
    elif a >= 1e4:
        s = f"{a / 1e3:.{decimals}f}K"
    else:
        s = f"{a:,.0f}"
    prefix = {"USD": "$", "GBP": "£", "EUR": "€"}.get(currency.upper(), f"{currency} " if currency else "")
    return f"{sign}{prefix}{s}"


def pct(x: float, decimals: int = 1) -> str:
    return f"{x * 100:.{decimals}f}%"
