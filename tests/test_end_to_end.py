"""The toolkit works on a dataset it has never seen, with nothing but a generated config."""
import json

import pandas as pd
import yaml

from churnkit.__main__ import main


def test_init_run_and_score_on_new_data(bank_csv, tmp_path):
    cfg_path = tmp_path / "bank.yaml"
    main(["init", str(bank_csv), "--id", "client_id", "--target", "exited", "-o", str(cfg_path)])
    cfg = yaml.safe_load(cfg_path.read_text())
    assert cfg["data"]["revenue_column"] == "monthly_fees_egp"
    assert cfg["data"]["tenure_column"] == "months_with_bank"
    assert cfg["business"]["currency"] == "EGP"

    out_dir = tmp_path / "out"
    cfg["output"]["dir"] = str(out_dir)
    cfg_path.write_text(yaml.safe_dump(cfg))
    main(["run", "--config", str(cfg_path), "--quiet"])

    for name in ["REPORT.md", "summary.json", "at_risk_customers.csv", "model.joblib",
                 "powerbi/customers.csv", "tables/segment_churn.csv", "figures/campaign.png",
                 "figures/campaign-dark.png"]:
        assert (out_dir / name).exists(), name
    summary = json.loads((out_dir / "summary.json").read_text())
    dash = json.loads((out_dir / "dashboard.json").read_text(encoding="utf-8"))  # data for the live dashboard
    assert dash["customers"]["n"] == summary["overview"]["customers"]
    assert dash["customers"]["churned"].count("1") == summary["overview"]["churned"]
    best = {m["model"]: m for m in summary["model"]["metrics"]}[summary["model"]["best"]]
    assert best["roc_auc"] > 0.65
    assert summary["campaign"]["best_net_value"] >= summary["campaign"]["everyone_net_value"]

    new = pd.read_csv(bank_csv).drop(columns=["exited"]).head(50)
    new_path = tmp_path / "new.csv"
    new.to_csv(new_path, index=False)
    main(["score", "--config", str(cfg_path), "--input", str(new_path), "-o", str(tmp_path / "scored.csv")])
    scored = pd.read_csv(tmp_path / "scored.csv")
    assert len(scored) == 50 and scored["churn_score"].between(0, 1).all()


def test_report_mentions_every_section(bank_csv, tmp_path):
    from churnkit.config import validate
    from churnkit.pipeline import run

    cfg = validate({"data": {"path": str(bank_csv), "id_column": "client_id", "target_column": "exited",
                             "positive_label": 1, "revenue_column": "monthly_fees_egp"},
                    "output": {"dir": str(tmp_path / "r"), "figures": False, "powerbi": False}})
    run(cfg, quiet=True)
    text = (tmp_path / "r" / "REPORT.md").read_text(encoding="utf-8")
    for heading in ["Headline numbers", "Where churn concentrates", "How well the model predicts",
                    "Who to target", "Watch list", "Data checks"]:
        assert heading in text
