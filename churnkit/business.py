"""Turn churn scores into money: who to target, what it is worth, who to call first.

The retention campaign is *backtested* on real outcomes: customers are ranked by
their out-of-fold churn score, and for every possible campaign size we count the
customers who actually churned among those contacted.

    value kept  = revenue of churners reached x gross margin x success rate x horizon
    cost        = customers contacted x cost per contact
    net value   = value kept - cost

The four inputs (margin, success rate, horizon, cost) are business assumptions
set in the config, so finance or marketing can replace them with real figures.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import TARGET, Dataset


def gains_table(y: np.ndarray, score: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Customers split into equal groups from riskiest to safest."""
    order = np.argsort(-score, kind="stable")
    y_sorted = y[order]
    groups = np.array_split(np.arange(len(y)), bins)
    total_churn = y.sum()
    rows, cum_c, cum_n = [], 0, 0
    for i, idx in enumerate(groups, start=1):
        churned = int(y_sorted[idx].sum())
        cum_c += churned
        cum_n += len(idx)
        rows.append({
            "group": i,
            "customers": len(idx),
            "churned": churned,
            "churn_rate": churned / len(idx),
            "min_score": float(score[order][idx].min()),
            "share_of_customers_cum": cum_n / len(y),
            "share_of_churners_cum": cum_c / total_churn if total_churn else np.nan,
            "lift": (churned / len(idx)) / y.mean() if y.mean() else np.nan,
        })
    return pd.DataFrame(rows)


def capture_curve(y: np.ndarray, score: np.ndarray) -> pd.DataFrame:
    """Share of all churners reached when contacting the riskiest x% of customers."""
    order = np.argsort(-score, kind="stable")
    cum = np.cumsum(y[order])
    n = len(y)
    share = np.arange(1, n + 1) / n
    return pd.DataFrame({"share_contacted": np.r_[0, share], "share_of_churners": np.r_[0, cum / cum[-1]]})


def profit_curve(y: np.ndarray, score: np.ndarray, revenue: np.ndarray, cfg: dict,
                 steps: int = 100) -> pd.DataFrame:
    b = cfg["business"]
    value_factor = float(b["gross_margin"]) * float(b["offer_success_rate"]) * float(b["value_horizon_periods"])
    cost = float(b["retention_offer_cost"])
    order = np.argsort(-score, kind="stable")
    y_s, r_s = y[order], revenue[order]
    kept_cum = np.cumsum(r_s * y_s) * value_factor
    churn_cum = np.cumsum(y_s)
    n = len(y)
    total_kept = kept_cum[-1]
    rows = []
    for k in range(1, steps + 1):
        m = int(np.ceil(n * k / steps))
        kept, spend = float(kept_cum[m - 1]), m * cost
        rows.append({
            "share_contacted": k / steps,
            "customers_contacted": m,
            "churners_reached": int(churn_cum[m - 1]),
            "share_of_churners": float(churn_cum[m - 1] / churn_cum[-1]),
            "value_kept": kept,
            "cost": spend,
            "net_value": kept - spend,
            "random_net_value": total_kept * m / n - spend,
        })
    return pd.DataFrame(rows)


def campaign_summary(curve: pd.DataFrame) -> dict:
    best = curve.loc[curve["net_value"].idxmax()]
    everyone = curve.iloc[-1]
    random_same = float(best["random_net_value"])
    return {
        "best_share_contacted": float(best["share_contacted"]),
        "best_customers_contacted": int(best["customers_contacted"]),
        "best_churners_reached": int(best["churners_reached"]),
        "best_share_of_churners": float(best["share_of_churners"]),
        "best_net_value": float(best["net_value"]),
        "best_value_kept": float(best["value_kept"]),
        "best_cost": float(best["cost"]),
        "random_net_value_same_size": random_same,
        "everyone_net_value": float(everyone["net_value"]),
        "everyone_cost": float(everyone["cost"]),
    }


RISK_BANDS = [(0.50, "High"), (0.25, "Medium"), (0.0, "Low")]


def risk_band(score: np.ndarray) -> np.ndarray:
    out = np.full(len(score), "Low", dtype=object)
    for threshold, label in reversed(RISK_BANDS):
        out[score >= threshold] = label
    return out


def watch_list(ds: Dataset, score: np.ndarray, cfg: dict) -> pd.DataFrame:
    """Customers who are still active, ranked by the revenue the model says is at risk."""
    df = ds.df
    active = df[TARGET].to_numpy() == 0
    out = pd.DataFrame({ds.id_col: df[ds.id_col].to_numpy()[active], "churn_score": score[active]})
    out["risk_band"] = risk_band(out["churn_score"].to_numpy())
    if ds.revenue:
        out["revenue_per_period"] = df[ds.revenue].to_numpy()[active]
        out["expected_revenue_at_risk"] = out["churn_score"] * out["revenue_per_period"]
        out = out.sort_values("expected_revenue_at_risk", ascending=False)
    else:
        out = out.sort_values("churn_score", ascending=False)
    out["churn_score"] = out["churn_score"].round(4)
    if "expected_revenue_at_risk" in out:
        out["expected_revenue_at_risk"] = out["expected_revenue_at_risk"].round(2)
    return out.reset_index(drop=True)


def risk_summary(watch: pd.DataFrame, cfg: dict) -> dict:
    out = {
        "active_customers": int(len(watch)),
        "high_risk_customers": int((watch["risk_band"] == "High").sum()),
        "medium_risk_customers": int((watch["risk_band"] == "Medium").sum()),
    }
    if "expected_revenue_at_risk" in watch:
        per_year = float(cfg["business"]["periods_per_year"])
        at_risk = float(watch["expected_revenue_at_risk"].sum())
        out.update(
            expected_revenue_at_risk_per_period=at_risk,
            expected_revenue_at_risk_per_year=at_risk * per_year,
            high_risk_revenue_per_period=float(watch.loc[watch["risk_band"] == "High", "revenue_per_period"].sum()),
        )
    return out
