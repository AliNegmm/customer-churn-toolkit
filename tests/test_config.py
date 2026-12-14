import pytest

from churnkit.config import ConfigError, validate


def base(**data):
    return {"data": {"path": "x.csv", "id_column": "id", "target_column": "churn", **data}}


def test_defaults_fill_in_everything():
    cfg = validate(base())
    assert cfg["business"]["gross_margin"] == 0.60
    assert cfg["model"]["folds"] == 5
    assert cfg["data"]["numeric_columns"] == []


def test_missing_required_keys_are_named():
    with pytest.raises(ConfigError, match="data.target_column"):
        validate({"data": {"path": "x.csv", "id_column": "id"}})


@pytest.mark.parametrize("key,value", [("gross_margin", 1.5), ("offer_success_rate", -0.1)])
def test_shares_must_be_between_0_and_1(key, value):
    raw = base()
    raw["business"] = {key: value}
    with pytest.raises(ConfigError, match=key):
        validate(raw)


def test_tenure_bands_must_increase():
    raw = base()
    raw["analysis"] = {"tenure_bands": [0, 12, 6]}
    with pytest.raises(ConfigError, match="tenure_bands"):
        validate(raw)
