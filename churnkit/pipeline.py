"""Run the whole analysis from a config and write every output."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import analysis, business, charts, model, report, web
from .data import TARGET, Dataset, band, prepare

CSV_ENCODING = "utf-8-sig"  # opens cleanly in Excel and Power BI


def _say(msg: str, quiet: bool) -> None:
    if not quiet:
        print(msg, flush=True)


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return None if np.isnan(obj) else float(obj)
    if isinstance(obj, float) and np.isnan(obj):
        return None
    return obj


def powerbi_customers(ds: Dataset, score: np.ndarray, cfg: dict) -> pd.DataFrame:
    """One tidy row per customer with generic column names, so the DAX measures work for any dataset."""
    df = ds.df
    out = pd.DataFrame({"customer_id": df[ds.id_col].to_numpy(), "churned": df[TARGET].to_numpy()})
    if ds.revenue:
        out["revenue"] = df[ds.revenue].to_numpy()
    if ds.tenure:
        out["tenure"] = df[ds.tenure].to_numpy()
        out["tenure_band"] = band(df[ds.tenure], cfg["analysis"]["tenure_bands"]).astype(str).to_numpy()
    out["churn_score"] = np.round(score, 4)
    out["risk_band"] = business.risk_band(score)
    for col in ds.categorical:
        out[col] = df[col].to_numpy()
    return out


def run(cfg: dict, quiet: bool = False) -> dict:
    out = Path(cfg["output"]["dir"])
    (out / "tables").mkdir(parents=True, exist_ok=True)

    _say(f"Reading {cfg['data']['path']} ...", quiet)
    ds = prepare(cfg)
    _say(f"  {ds.quality['rows_out']:,} customers, {len(ds.numeric)} numeric and "
         f"{len(ds.categorical)} category columns, churn rate {ds.quality['churn_rate']:.1%}", quiet)

    ov = analysis.overview(ds, cfg)
    tables, ranking = analysis.segment_tables(ds, cfg)

    _say("Training and comparing models (cross-validation) ...", quiet)
    res = model.evaluate(ds, cfg)
    best = res.metrics.set_index("model").loc[res.best]
    _say(f"  best model: {res.best} (ROC-AUC {best['roc_auc']:.3f})", quiet)

    y, score = ds.y.to_numpy(), res.best_scores
    gains = business.gains_table(y, score)
    capture = business.capture_curve(y, score)
    curve = campaign = None
    if ds.revenue:
        curve = business.profit_curve(y, score, ds.df[ds.revenue].to_numpy(dtype=float), cfg)
        campaign = business.campaign_summary(curve)
    watch = business.watch_list(ds, score, cfg)
    risk = business.risk_summary(watch, cfg)

    charted = [f for f in ranking["feature"] if f != ds.tenure][: int(cfg["analysis"]["segment_charts"])]
    figures = {}
    if cfg["output"]["figures"]:
        _say("Drawing charts ...", quiet)
        figures = charts.render_all(out, tables=tables, ranking=ranking, ov=ov, cfg=cfg, ds=ds, res=res,
                                    gains=gains, capture=capture, curve=curve, campaign=campaign)

    _say(f"Writing outputs to {out}/ ...", quiet)
    long = pd.concat([t.rename(columns={t.columns[0]: "segment"}).assign(feature=f)
                      for f, t in tables.items()], ignore_index=True)
    long = long[["feature", *[c for c in long.columns if c != "feature"]]]
    long.to_csv(out / "tables" / "segment_churn.csv", index=False, encoding=CSV_ENCODING)
    ranking.to_csv(out / "tables" / "feature_strength.csv", index=False, encoding=CSV_ENCODING)
    res.metrics.to_csv(out / "tables" / "model_metrics.csv", index=False, encoding=CSV_ENCODING)
    res.importance.to_csv(out / "tables" / "feature_importance.csv", index=False, encoding=CSV_ENCODING)
    gains.to_csv(out / "tables" / "risk_groups.csv", index=False, encoding=CSV_ENCODING)
    if curve is not None:
        curve.to_csv(out / "tables" / "campaign_curve.csv", index=False, encoding=CSV_ENCODING)
    watch.to_csv(out / "at_risk_customers.csv", index=False, encoding=CSV_ENCODING)

    if cfg["output"]["powerbi"]:
        (out / "powerbi").mkdir(exist_ok=True)
        powerbi_customers(ds, score, cfg).to_csv(out / "powerbi" / "customers.csv", index=False,
                                                 encoding=CSV_ENCODING)
        long.to_csv(out / "powerbi" / "segments.csv", index=False, encoding=CSV_ENCODING)

    # data file for the live dashboard (docs/index.html): output.web sets where; default is next to the report
    web_path = cfg["output"].get("web") or (out / "dashboard.json")
    web.write(web_path, web.build(
        cfg, y, score, ds.df[ds.revenue].to_numpy(dtype=float) if ds.revenue else None, ov, res.metrics, res.best,
        ranking, long, watch, ds.id_col))

    joblib.dump({"pipeline": res.fitted, "numeric": ds.numeric, "categorical": ds.categorical,
                 "id_column": ds.id_col, "model": res.best}, out / "model.joblib")

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": cfg["project"]["name"],
        "data_path": str(cfg["data"]["path"]),
        "overview": ov,
        "model": {"best": res.best, "metrics": res.metrics.to_dict(orient="records"), **res.notes},
        "top_features": res.importance.head(5).to_dict(orient="records"),
        "campaign": campaign,
        "risk": risk,
        "assumptions": cfg["business"],
        "data_quality": ds.quality,
    }
    (out / "summary.json").write_text(json.dumps(_jsonable(summary), indent=2), encoding="utf-8")

    results = dict(cfg=cfg, ds=ds, overview=ov, tables=tables, ranking=ranking, model=res, gains=gains,
                   campaign=campaign, watch=watch, risk=risk, figures=figures, charted_features=charted)
    report_path = report.write(results, out)
    _say(f"Done. Open {report_path} for the full report.", quiet)
    results["summary"] = summary
    return results
