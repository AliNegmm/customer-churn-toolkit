import numpy as np
import pytest

from churnkit.business import campaign_summary, gains_table, profit_curve, risk_band
from churnkit.config import validate

CFG = validate({
    "data": {"path": "x", "id_column": "id", "target_column": "t"},
    "business": {"gross_margin": 0.5, "offer_success_rate": 0.5, "value_horizon_periods": 2,
                 "retention_offer_cost": 1},
})


def test_profit_curve_matches_hand_calculation():
    y = np.array([1, 0, 1, 0])
    score = np.array([0.9, 0.8, 0.7, 0.1])
    revenue = np.array([10.0, 10.0, 20.0, 10.0])
    curve = profit_curve(y, score, revenue, CFG, steps=4)
    # value kept per churner reached = revenue x 0.5 margin x 0.5 success x 2 periods = revenue x 0.5
    assert curve["value_kept"].tolist() == [5.0, 5.0, 15.0, 15.0]
    assert curve["net_value"].tolist() == [4.0, 3.0, 12.0, 11.0]
    assert curve["random_net_value"].tolist() == pytest.approx([15 / 4 - 1, 15 / 2 - 2, 45 / 4 - 3, 15 - 4])
    best = campaign_summary(curve)
    assert best["best_share_contacted"] == 0.75 and best["best_churners_reached"] == 2


def test_gains_table_adds_up():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 1000)
    score = rng.random(1000)
    g = gains_table(y, score)
    assert g["customers"].sum() == 1000
    assert g["churned"].sum() == y.sum()
    assert g["share_of_churners_cum"].iloc[-1] == pytest.approx(1.0)


def test_risk_bands():
    assert risk_band(np.array([0.9, 0.5, 0.3, 0.25, 0.1])).tolist() == ["High", "High", "Medium", "Medium", "Low"]
