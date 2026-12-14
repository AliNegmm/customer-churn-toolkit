"""The report's charts. Each ``draw_*`` returns a function that ``style.render`` calls
once per theme (light and dark)."""
from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter, PercentFormatter

from . import style
from .style import freeze_layout, hbars, money, pct, render, vbars

WIDTH = 8.0  # inches; 1,600 px at 200 dpi


def pretty(name: str) -> str:
    """'MonthlyCharges' / 'monthly_charges' -> 'Monthly charges'."""
    import re
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name)).replace("_", " ").split()
    upper = {"egp", "usd", "eur", "gbp", "sar", "aed", "id", "tv", "mrr", "arpu", "sms", "vip"}
    text = " ".join(w.upper() if w.lower() in upper else (w if w.isupper() and len(w) > 1 else w.lower())
                    for w in words)
    return text[:1].upper() + text[1:]


def titled(ax, title: str, sub: str | None, t: dict) -> None:
    ax.set_title(title, pad=24 if sub else 10)
    if sub:
        ax.annotate(sub, (0, 1), xycoords="axes fraction", xytext=(0, 7), textcoords="offset points",
                    ha="left", va="bottom", fontsize=9, color=t["ink2"])


def _wrap(label: str, width: int = 22) -> str:
    return "\n".join(textwrap.wrap(str(label), width)) or str(label)


def _ref_label(ax, value: float, text: str, t: dict) -> None:
    """Vertical dashed reference line labelled under the plot."""
    ax.axvline(value, color=t["ink2"], lw=1.1, ls=(0, (6, 4)), zorder=3)
    ax.annotate(text, (value, 0), xycoords=("data", "axes fraction"), xytext=(0, -4),
                textcoords="offset points", ha="center", va="top", fontsize=8, color=t["ink2"])


def segments_chart(tables: dict[str, pd.DataFrame], features: list[str], overall: float,
                   min_share: float):
    n = len(features)
    cols = 2 if n > 1 else 1
    rows = int(np.ceil(n / cols))
    shown = {}
    for f in features:
        t = tables[f]
        shown[f] = t[t["share_of_customers"] >= min_share]
    row_bars = [max(len(shown[f]) for f in features[r * cols:(r + 1) * cols]) for r in range(rows)]
    heights = [0.42 * b + 1.05 for b in row_bars]

    def draw(t: dict):
        fig, axes = plt.subplots(rows, cols, figsize=(WIDTH, sum(heights) + 0.5), layout="constrained",
                                 squeeze=False, gridspec_kw={"height_ratios": heights})
        fig.get_layout_engine().set(h_pad=0.12, w_pad=0.25)
        fig.suptitle("Where churn concentrates", x=0.01, ha="left", fontsize=13,
                     fontweight="semibold", color=t["ink"])
        xmax = max(float(s["churn_rate"].max()) for s in shown.values()) * 1.28
        prepared = []
        for i, (ax, f) in enumerate(zip(axes.flat, features)):
            s = shown[f]
            nb = row_bars[i // cols]
            ys = np.arange(len(s))[::-1] + (nb - len(s))
            ax.set_ylim(-0.6, nb - 0.4)
            ax.set_xlim(0, xmax)
            ax.set_yticks(ys, [_wrap(v) for v in s.iloc[:, 0]])
            ax.tick_params(axis="y", length=0, pad=6)
            ax.set_xticks([])
            ax.set_xlabel(" ", fontsize=8)  # reserves room for the reference-line label
            ax.spines["bottom"].set_visible(False)
            ax.set_title(pretty(f), fontsize=10.5)
            prepared.append((ax, s, ys))
        for ax in list(axes.flat)[n:]:
            ax.set_visible(False)
        freeze_layout(fig)
        for ax, s, ys in prepared:
            rates = s["churn_rate"].to_numpy()
            colors = [t["series"][0] if r > overall else t["muted"] for r in rates]
            hbars(ax, ys, rates, colors)
            _ref_label(ax, overall, f"avg {pct(overall)}", t)
            for y, r in zip(ys, rates):
                ax.annotate(pct(r), (r, y), xytext=(5, 0), textcoords="offset points",
                            va="center", ha="left", fontsize=8.5, color=t["ink"], zorder=5,
                            bbox=dict(boxstyle="square,pad=0.15", fc=t["surface"], ec="none"))
        return fig

    return draw


def tenure_title(rates: np.ndarray) -> str:
    if len(rates) >= 2 and rates[0] == rates.max() and rates[-1] < rates[0]:
        return "Churn is highest among the newest customers"
    if len(rates) >= 2 and rates[-1] == rates.max() and rates[0] < rates[-1]:
        return "Churn is highest among the longest-standing customers"
    return "Churn rate by tenure"


def tenure_chart(table: pd.DataFrame, overall: float, label: str):
    def draw(t: dict):
        fig, ax = plt.subplots(figsize=(WIDTH, 3.6), layout="constrained")
        xs = np.arange(len(table))
        rates = table["churn_rate"].to_numpy()
        ax.set_xlim(-0.6, len(table) - 0.4)
        ax.set_ylim(0, max(rates.max(), overall) * 1.22)
        ax.set_xticks(xs, table.iloc[:, 0].astype(str))
        ax.tick_params(axis="x", length=0, pad=6)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.set_xlabel(label)
        ax.set_title(tenure_title(rates))
        freeze_layout(fig)
        vbars(ax, xs, rates, [t["series"][0]] * len(xs))
        for x, r in zip(xs, rates):
            ax.annotate(pct(r), (x, r), xytext=(0, 4), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8.5, color=t["ink"])
        ax.axhline(overall, color=t["ink2"], lw=1.1, ls=(0, (6, 4)), zorder=0.5)
        ax.annotate(f"average {pct(overall)}", (1.0, overall), xycoords=("axes fraction", "data"),
                    xytext=(0, 4), textcoords="offset points", ha="right", va="bottom",
                    fontsize=8, color=t["ink2"])
        return fig

    return draw


def roc_chart(roc: dict, metrics: pd.DataFrame, best: str):
    auc = dict(zip(metrics["model"], metrics["roc_auc"]))

    def draw(t: dict):
        fig, ax = plt.subplots(figsize=(WIDTH * 0.62, 4.6), layout="constrained")
        ax.plot([0, 1], [0, 1], color=t["ink2"], lw=1.1, ls=(0, (6, 4)), zorder=1)
        ax.annotate("random guess", (0.62, 0.62), xytext=(4, -10), textcoords="offset points",
                    fontsize=8, color=t["ink2"], rotation=0)
        names = list(roc)
        for i, name in enumerate(names):
            fpr, tpr = roc[name]
            ax.plot(fpr, tpr, color=t["series"][i], lw=1.8, zorder=3 if name == best else 2,
                    label=f"{name}  (AUC {auc[name]:.3f})")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.0)
        ax.set_xlabel("Share of loyal customers wrongly flagged")
        ax.set_ylabel("Share of churners caught")
        ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.grid(True, axis="both")
        ax.set_axisbelow(True)
        ax.legend(loc="lower right")
        ax.set_title("How well each model ranks churners")
        return fig

    return draw


def drivers_chart(importance: pd.DataFrame, top: int = 10):
    imp = importance.head(top)

    def draw(t: dict):
        fig, ax = plt.subplots(figsize=(WIDTH, 0.36 * len(imp) + 1.3), layout="constrained")
        ys = np.arange(len(imp))[::-1]
        vals = imp["auc_drop"].clip(lower=0).to_numpy()
        ax.set_ylim(-0.6, len(imp) - 0.4)
        ax.set_xlim(0, vals.max() * 1.18)
        ax.set_yticks(ys, [pretty(f) for f in imp["feature"]])
        ax.tick_params(axis="y", length=0, pad=6)
        ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
        titled(ax, "What the model relies on most",
               "Drop in ROC-AUC when each column is shuffled on held-out customers", t)
        freeze_layout(fig)
        hbars(ax, ys, vals, [t["series"][0]] * len(ys), bar_px=34)
        for y, v in zip(ys, vals):
            ax.annotate(f"{v:.3f}", (v, y), xytext=(5, 0), textcoords="offset points",
                        va="center", fontsize=8.5, color=t["ink"])
        return fig

    return draw


def capture_chart(capture: pd.DataFrame, gains: pd.DataFrame, mark_share: float = 0.2):
    row = gains.iloc[(gains["share_of_customers_cum"] - mark_share).abs().argmin()]

    def draw(t: dict):
        fig, ax = plt.subplots(figsize=(WIDTH * 0.62, 4.6), layout="constrained")
        ax.plot([0, 1], [0, 1], color=t["ink2"], lw=1.1, ls=(0, (6, 4)), zorder=1)
        ax.annotate("random order", (0.55, 0.55), xytext=(6, -12), textcoords="offset points",
                    fontsize=8, color=t["ink2"])
        ax.plot(capture["share_contacted"], capture["share_of_churners"], color=t["series"][0], lw=1.8, zorder=3)
        x, y = row["share_of_customers_cum"], row["share_of_churners_cum"]
        ax.plot([x], [y], "o", ms=7, color=t["series"][0], mec=t["surface"], mew=2, zorder=4)
        ax.annotate(f"Top {pct(x, 0)} of customers\n= {pct(y, 0)} of all churners", (x, y),
                    xytext=(0.03, 0.93), textcoords="axes fraction", ha="left", va="top", fontsize=9,
                    color=t["ink"], arrowprops=dict(arrowstyle="-", color=t["ink2"], lw=0.8,
                                                    shrinkA=2, shrinkB=5))
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.02)
        ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.yaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.set_xlabel("Customers contacted, riskiest first")
        ax.set_ylabel("Share of all churners reached")
        ax.grid(True)
        ax.set_axisbelow(True)
        ax.set_title(f"The riskiest {pct(x, 0)} of customers include {pct(y, 0)} of churners")
        return fig

    return draw


def campaign_chart(curve: pd.DataFrame, summary: dict, currency: str):
    def draw(t: dict):
        fig, ax = plt.subplots(figsize=(WIDTH, 4.2), layout="constrained")
        x = curve["share_contacted"]
        ax.axhline(0, color=t["axis"], lw=0.8, zorder=1)
        ax.plot(x, curve["random_net_value"], color=t["series"][1], lw=1.8, label="Random selection", zorder=2)
        ax.plot(x, curve["net_value"], color=t["series"][0], lw=1.8, label="Riskiest first (model)", zorder=3)
        bx, by = summary["best_share_contacted"], summary["best_net_value"]
        ax.plot([bx], [by], "o", ms=7, color=t["series"][0], mec=t["surface"], mew=2, zorder=4, clip_on=False)
        ax.annotate(f"Best: contact the riskiest {pct(bx, 0)}\nnet value {money(by, currency)}",
                    (bx, by), xytext=(12, 2), textcoords="offset points", va="bottom", fontsize=9,
                    color=t["ink"])
        ex, ey = 1.0, summary["everyone_net_value"]
        ax.plot([ex], [ey], "o", ms=6, color=t["series"][0], mec=t["surface"], mew=2, zorder=4, clip_on=False)
        ax.annotate(f"Contact everyone: {money(ey, currency)}", (ex, ey), xytext=(0.80, 0.24),
                    textcoords="axes fraction", ha="right", va="center", fontsize=8.5, color=t["ink2"],
                    arrowprops=dict(arrowstyle="-", color=t["ink2"], lw=0.8, shrinkA=3, shrinkB=5))
        ax.set_xlim(0, 1.0)
        lo = min(curve["random_net_value"].min(), curve["net_value"].min(), 0)
        ax.set_ylim(lo * 1.15 if lo < 0 else 0, by * 1.35)
        ax.xaxis.set_major_formatter(PercentFormatter(1.0, decimals=0))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: money(v, currency, 0)))
        ax.set_xlabel("Share of customers who get a retention offer")
        ax.set_ylabel("Net value of the campaign")
        ax.grid(True, axis="y")
        ax.set_axisbelow(True)
        ax.legend(loc="upper right", ncols=2)
        if bx < 1.0 and by > summary["everyone_net_value"]:
            ax.set_title(f"Offering the deal to the riskiest {pct(bx, 0)} earns the most")
        else:
            ax.set_title("Net value of a retention campaign by size")
        return fig

    return draw


def render_all(out_dir: Path, *, tables, ranking, ov, cfg, ds, res, gains, capture, curve, campaign) -> dict:
    fig_dir = Path(out_dir) / "figures"
    a = cfg["analysis"]
    figs = {}
    pick = [f for f in ranking["feature"] if f != ds.tenure][: int(a["segment_charts"])]
    figs["segments"] = render(segments_chart(tables, pick, ov["churn_rate"], a["min_segment_share"]),
                              fig_dir, "segments")
    if ds.tenure:
        figs["tenure"] = render(tenure_chart(tables[ds.tenure], ov["churn_rate"], a.get("tenure_label") or pretty(ds.tenure)),
                                fig_dir, "tenure")
    figs["roc"] = render(roc_chart(res.roc, res.metrics, res.best), fig_dir, "model_roc")
    figs["drivers"] = render(drivers_chart(res.importance), fig_dir, "drivers")
    figs["capture"] = render(capture_chart(capture, gains), fig_dir, "capture")
    if curve is not None:
        figs["campaign"] = render(campaign_chart(curve, campaign, cfg["business"]["currency"]),
                                  fig_dir, "campaign")
    return {k: {m: p.relative_to(out_dir).as_posix() for m, p in v.items()} for k, v in figs.items()}


__all__ = ["render_all", "style"]
