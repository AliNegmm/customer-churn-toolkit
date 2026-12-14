"""Make a SYNTHETIC retail-bank customer file to show the toolkit on a different dataset.

The numbers are simulated (no real customers). The point is that the column
names, the churn label and the currency are all different from the telecom
demo, and the toolkit handles it with nothing but a new config:

    python examples/make_bank_data.py
    python -m churnkit init data/examples/bank_customers_synthetic.csv --id client_id --target exited --revenue monthly_fees_egp
    python -m churnkit run --config configs/bank_customers_synthetic.yaml
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

GOVERNORATES = ["Cairo", "Giza", "Alexandria", "Dakahlia", "Sharqia", "Qalyubia", "Gharbia", "Aswan"]


def make(n: int = 8000, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.integers(21, 70, n)
    months = np.clip(rng.gamma(2.0, 22.0, n).round(), 1, 180).astype(int)
    products = rng.choice([1, 2, 3, 4], n, p=[0.45, 0.35, 0.15, 0.05])
    channel = rng.choice(["Mobile app", "Branch", "Both"], n, p=[0.45, 0.30, 0.25])
    salary = rng.choice(["Yes", "No"], n, p=[0.40, 0.60])
    card = rng.choice(["Yes", "No"], n, p=[0.55, 0.45])
    complaints = rng.poisson(0.4, n)
    gov = rng.choice(GOVERNORATES, n, p=[0.30, 0.18, 0.16, 0.08, 0.08, 0.08, 0.07, 0.05])
    balance = np.round(rng.lognormal(10.2, 1.1, n), -1)
    fees = np.round(35 + 40 * products + 0.0008 * balance + rng.normal(0, 10, n), 2).clip(20)

    logit = (
        -1.1
        - 0.018 * months
        - 0.55 * (products - 1)
        + 0.65 * complaints
        - 0.9 * (salary == "Yes")
        + 0.45 * (channel == "Branch")
        - 0.35 * (card == "Yes")
        + 0.012 * (age - 40)
        + 0.004 * (fees - 120)
        + rng.normal(0, 0.6, n)
    )
    exited = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)

    df = pd.DataFrame({
        "client_id": [f"EG{100000 + i}" for i in range(n)],
        "age": age,
        "months_with_bank": months,
        "products_held": products,
        "main_channel": channel,
        "salary_account": salary,
        "has_credit_card": card,
        "complaints_last_year": complaints,
        "governorate": gov,
        "avg_balance_egp": balance,
        "monthly_fees_egp": fees,
        "exited": exited,
    })
    # A little real-world mess for the cleaning step to handle.
    df.loc[rng.choice(n, 25, replace=False), "avg_balance_egp"] = np.nan
    df.loc[rng.choice(n, 15, replace=False), "main_channel"] = ""
    return df


if __name__ == "__main__":
    out = Path("data/examples/bank_customers_synthetic.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = make()
    data.to_csv(out, index=False)
    print(f"Wrote {len(data):,} synthetic customers to {out} (churn rate {data['exited'].mean():.1%})")
