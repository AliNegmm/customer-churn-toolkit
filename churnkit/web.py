"""Data file for the live dashboard (docs/index.html).

The page recomputes the campaign curve in the browser as the assumption sliders move, so it needs every
customer's out-of-fold churn score, revenue and outcome. Those go in compact arrays (no names or IDs);
segment tables, the model comparison and the watch list are pre-computed here.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


def _clean(obj):
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return None if not np.isfinite(obj) else round(float(obj), 6)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def build(cfg: dict, y: np.ndarray, score: np.ndarray, revenue: np.ndarray | None, overview: dict,
          metrics: pd.DataFrame, best_model: str, ranking: pd.DataFrame, segments: pd.DataFrame,
          watch: pd.DataFrame, id_col: str, top_features: int = 8, watch_rows: int = 50) -> dict:
    min_share = float(cfg["analysis"]["min_segment_share"])
    feats = [f for f in ranking["feature"].tolist()][:top_features]
    seg = segments[segments["feature"].isin(feats) & (segments["share_of_customers"] >= min_share)]
    seg_out = []
    for f in feats:
        rows = seg[seg["feature"] == f]
        if rows.empty:
            continue
        seg_out.append({
            "feature": f,
            "label": cfg["analysis"].get("tenure_label") if f == cfg["data"].get("tenure_column") and cfg["analysis"].get("tenure_label") else f,
            "segments": [{"name": str(r.segment), "customers": int(r.customers), "churn_rate": float(r.churn_rate)}
                         for r in rows.itertuples()],
        })
    w = watch.head(watch_rows).rename(columns={id_col: "id"})
    order = np.argsort(-score, kind="stable")
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": {"name": cfg["project"]["name"], "description": (cfg["project"].get("description") or "").strip()},
        "assumptions": cfg["business"],
        "overview": overview,
        "model": {"best": best_model, "metrics": metrics.to_dict(orient="records")},
        "segments": seg_out,
        "watch": w.to_dict(orient="records"),
        # customers sorted from riskiest to safest
        "customers": {
            "n": int(len(y)),
            "churned": "".join("1" if v else "0" for v in y[order]),
            "score": [round(float(s), 4) for s in score[order]],
            "revenue": None if revenue is None else [round(float(r), 2) for r in revenue[order]],
        },
    }
    return _clean(data)


def write(path: str | Path, data: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return path
