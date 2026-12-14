"""Descriptive churn analysis: headline numbers and churn by segment."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import TARGET, Dataset, band


def overview(ds: Dataset, cfg: dict) -> dict:
    y = ds.y
    out = {
        "customers": int(len(y)),
        "churned": int(y.sum()),
        "churn_rate": float(y.mean()),
    }
    if ds.revenue:
        per_year = float(cfg["business"]["periods_per_year"])
        rev = ds.df[ds.revenue]
        lost = float(rev[y == 1].sum())
        out.update(
            revenue_per_period=float(rev.sum()),
            churned_revenue_per_period=lost,
            churned_revenue_share=lost / float(rev.sum()) if rev.sum() else float("nan"),
            churned_revenue_per_year=lost * per_year,
            avg_revenue_churned=float(rev[y == 1].mean()),
            avg_revenue_stayed=float(rev[y == 0].mean()),
        )
    return out


def cramers_v(x: pd.Series, y: pd.Series) -> float:
    """Strength of the link between a segment column and churn (0 = none, 1 = perfect)."""
    table = pd.crosstab(x, y).to_numpy(dtype=float)
    if table.shape[0] < 2 or table.shape[1] < 2:
        return 0.0
    n = table.sum()
    expected = table.sum(1, keepdims=True) * table.sum(0, keepdims=True) / n
    chi2 = ((table - expected) ** 2 / expected).sum()
    k = min(table.shape) - 1
    return float(np.sqrt(chi2 / (n * k)))


def segment_columns(ds: Dataset, cfg: dict) -> dict[str, pd.Series]:
    """Every feature as a segment column: categories as they are, numbers cut into bands."""
    cols: dict[str, pd.Series] = {}
    for col in ds.categorical:
        cols[col] = ds.df[col]
    for col in ds.numeric:
        edges = cfg["analysis"]["tenure_bands"] if col == ds.tenure else None
        cols[col] = band(ds.df[col], edges)
    return cols


def segment_tables(ds: Dataset, cfg: dict) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Churn rate per segment for every feature, plus a ranking of features by strength."""
    y = ds.y
    rev = ds.df[ds.revenue] if ds.revenue else None
    tables, ranking = {}, []
    for col, seg in segment_columns(ds, cfg).items():
        frame = pd.DataFrame({"segment": seg.astype(object), TARGET: y})
        if rev is not None:
            frame["revenue"] = rev
            frame["churned_revenue"] = rev.where(y == 1, 0.0)
        g = frame.groupby("segment", observed=True, sort=False)
        t = pd.DataFrame({"customers": g.size(), "churned": g[TARGET].sum()})
        t["churn_rate"] = t["churned"] / t["customers"]
        t["share_of_customers"] = t["customers"] / len(frame)
        if rev is not None:
            t["revenue"] = g["revenue"].sum()
            t["churned_revenue"] = g["churned_revenue"].sum()
            total_lost = frame["churned_revenue"].sum()
            t["share_of_churned_revenue"] = t["churned_revenue"] / total_lost if total_lost else np.nan
        if isinstance(seg.dtype, pd.CategoricalDtype):
            t = t.reindex([c for c in seg.cat.categories if c in t.index])
        else:
            t = t.sort_values("churn_rate", ascending=False)
        t.index.name = col
        tables[col] = t.reset_index()
        big = t[t["share_of_customers"] >= cfg["analysis"]["min_segment_share"]]
        top = big["churn_rate"].idxmax() if len(big) else None
        ranking.append({
            "feature": col,
            "strength": cramers_v(seg.astype(str), y),
            "highest_churn_segment": top,
            "highest_churn_rate": float(big.loc[top, "churn_rate"]) if top is not None else np.nan,
            "lowest_churn_rate": float(big["churn_rate"].min()) if len(big) else np.nan,
        })
    ranking = pd.DataFrame(ranking).sort_values("strength", ascending=False).reset_index(drop=True)
    return tables, ranking
