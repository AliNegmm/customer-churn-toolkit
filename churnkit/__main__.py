"""Command line: ``python -m churnkit <command>``.

    init   look at a data file and write a starter config
    run    run the full analysis from a config
    score  score new customers with the model saved by ``run``
    sql    run the SQL version of the KPIs with DuckDB
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def cmd_run(args) -> None:
    from .config import load_config
    from .pipeline import run

    run(load_config(args.config), quiet=args.quiet)


def cmd_init(args) -> None:
    from .scaffold import write_config

    out = args.output or f"configs/{Path(args.data).stem.split('.')[0]}.yaml"
    path = write_config(args.data, args.id, args.target, out, positive=args.positive,
                        revenue=args.revenue, tenure=args.tenure, name=args.name)
    print(f"Wrote {path}. Check the lines marked CHECK, then run:\n"
          f"  python -m churnkit run --config {Path(path).as_posix()}")


def cmd_score(args) -> None:
    import joblib
    import numpy as np
    import pandas as pd

    from .business import risk_band
    from .config import load_config
    from .data import clean_features, read_table

    cfg = load_config(args.config)
    model_path = Path(cfg["output"]["dir"]) / "model.joblib"
    if not model_path.exists():
        sys.exit(f"No saved model at {model_path}. Run `python -m churnkit run --config {args.config}` first.")
    saved = joblib.load(model_path)
    df = read_table(args.input)
    missing = [c for c in saved["numeric"] + saved["categorical"] if c not in df.columns]
    if missing:
        sys.exit(f"The new file is missing columns the model needs: {missing}")
    X, _, _ = clean_features(df, saved["numeric"], saved["categorical"])
    score = saved["pipeline"].predict_proba(X[saved["numeric"] + saved["categorical"]])[:, 1]
    out = pd.DataFrame({
        saved["id_column"]: df[saved["id_column"]] if saved["id_column"] in df else np.arange(len(df)),
        "churn_score": np.round(score, 4),
        "risk_band": risk_band(score),
    }).sort_values("churn_score", ascending=False)
    target = args.output or str(Path(args.input).with_name(Path(args.input).stem.split(".")[0] + "_scored.csv"))
    out.to_csv(target, index=False, encoding="utf-8-sig")
    print(f"Scored {len(out):,} customers with the {saved['model']} model -> {target}")
    print(out["risk_band"].value_counts().reindex(["High", "Medium", "Low"], fill_value=0).to_string())


def cmd_sql(args) -> None:
    try:
        import duckdb
    except ImportError:
        sys.exit("The SQL step needs DuckDB: pip install duckdb")
    from .sqlrun import run_file

    for title, frame in run_file(args.file, duckdb):
        print(f"\n-- {title}")
        print(frame.to_string(index=False))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="python -m churnkit", description="Customer churn & revenue-at-risk toolkit")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run the full analysis")
    r.add_argument("--config", required=True)
    r.add_argument("--quiet", action="store_true")
    r.set_defaults(func=cmd_run)

    i = sub.add_parser("init", help="write a starter config for a new data file")
    i.add_argument("data", help="path to your customer file (.csv, .xlsx, .parquet)")
    i.add_argument("--id", required=True, help="customer id column")
    i.add_argument("--target", required=True, help="churn column")
    i.add_argument("--positive", help="value in the churn column that means 'churned'")
    i.add_argument("--revenue", help="revenue column (guessed if not given)")
    i.add_argument("--tenure", help="tenure column (guessed if not given)")
    i.add_argument("--name", help="project name for the report")
    i.add_argument("-o", "--output", help="where to write the config (default configs/<file>.yaml)")
    i.set_defaults(func=cmd_init)

    s = sub.add_parser("score", help="score new customers with the saved model")
    s.add_argument("--config", required=True)
    s.add_argument("--input", required=True)
    s.add_argument("-o", "--output")
    s.set_defaults(func=cmd_score)

    q = sub.add_parser("sql", help="run a .sql file with DuckDB and print each result")
    q.add_argument("file", nargs="?", default="sql/churn_kpis.sql")
    q.set_defaults(func=cmd_sql)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
