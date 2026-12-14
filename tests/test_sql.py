"""The SQL version of the KPIs agrees with the Python version."""
import pytest

duckdb = pytest.importorskip("duckdb")

from churnkit import analysis  # noqa: E402
from churnkit.config import load_config  # noqa: E402
from churnkit.data import prepare  # noqa: E402
from churnkit.sqlrun import run_file, split_statements  # noqa: E402


def test_split_statements_keeps_titles():
    parts = split_statements("-- one; with a semicolon\nSELECT 1;\n\n-- two\nSELECT\n  2;\n")
    assert [t for t, _ in parts] == ["one; with a semicolon", "two"]


def test_sql_matches_python(root, monkeypatch):
    monkeypatch.chdir(root)
    results = dict(run_file(root / "sql" / "churn_kpis.sql", duckdb))
    cfg = load_config(root / "configs" / "telco.yaml")
    ds = prepare(cfg)
    ov = analysis.overview(ds, cfg)
    head = next(v for k, v in results.items() if k.startswith("1.")).iloc[0]
    assert head["customers"] == ov["customers"]
    assert head["churned"] == ov["churned"]
    assert head["churned_revenue"] == pytest.approx(ov["churned_revenue_per_period"], abs=0.01)

    tables, _ = analysis.segment_tables(ds, cfg)
    py = tables["tenure"].set_index("tenure")["churned"].astype(int).to_dict()
    sql = next(v for k, v in results.items() if k.startswith("3.")).set_index("tenure_band")["churned"].to_dict()
    assert sql == py
