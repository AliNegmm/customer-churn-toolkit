import numpy as np
import pandas as pd
import pytest

from churnkit.config import ConfigError, validate
from churnkit.data import TARGET, band, infer_columns, prepare, to_flag


def cfg_for(**data):
    return validate({"data": {"path": "unused.csv", "id_column": "id", "target_column": "left", **data}})


def sample():
    return pd.DataFrame({
        "id": ["a", "b", "c", "d", "d", "e"],
        "left": ["Yes", "No", "No", "Yes", "Yes", ""],
        "plan": ["Basic", "Pro", "Basic", " Pro ", " Pro ", "Basic"],
        "spend": ["10.5", "20", " ", "40", "40", "50"],
        "free_text": ["note 1", "note 2", "note 3", "note 4", "note 4", "note 5"],
    })


@pytest.mark.parametrize("values,label,expected", [
    (["Yes", "No", "yes "], "Yes", [1, 0, 1]),
    ([1, 0, 1], "Yes", [1, 0, 1]),
    ([True, False, True], "Yes", [1, 0, 1]),
    (["churned", "active", "churned"], "churned", [1, 0, 1]),
])
def test_to_flag(values, label, expected):
    assert to_flag(pd.Series(values), label).tolist() == expected


def test_prepare_cleans_and_counts_what_it_changed():
    ds = prepare(cfg_for(numeric_columns=["spend"], categorical_columns=["plan"]), sample())
    q = ds.quality
    assert q["duplicate_ids_removed"] == 1
    assert q["missing_target_removed"] == 1
    assert q["numeric_missing"]["spend"]["blank"] == 1
    assert ds.df["plan"].tolist() == ["Basic", "Pro", "Basic", "Pro"]
    assert ds.df[TARGET].tolist() == [1, 0, 0, 1]


def test_auto_detects_types_and_leaves_out_id_like_text():
    df = pd.DataFrame({
        "n": np.arange(100) * 1.5,
        "flag": [0, 1] * 50,
        "text_num": [str(i) for i in range(100)],
        "cat": ["x", "y", "z", "w"] * 25,
        "ref": [f"ref-{i}" for i in range(100)],
        "const": ["same"] * 100,
    })
    numeric, categorical, dropped = infer_columns(df, set(), max_categories=30)
    assert set(numeric) == {"n", "text_num"}
    assert set(categorical) == {"flag", "cat"}
    assert set(dropped) == {"ref", "const"}


def test_missing_columns_are_reported_clearly():
    with pytest.raises(ConfigError, match="not in the data"):
        prepare(cfg_for(revenue_column="mrr"), sample())


def test_wrong_positive_label_explains_itself():
    with pytest.raises(ConfigError, match="positive_label"):
        prepare(cfg_for(positive_label="Churned"), sample())


def test_band_small_counts_are_kept_as_values():
    out = band(pd.Series([1, 2, 2, 3, 4, 1]))
    assert list(out.cat.categories) == ["1", "2", "3", "4"]


def test_band_quintiles_have_readable_ordered_labels():
    out = band(pd.Series(np.arange(1, 1001) * 100.0))
    cats = list(out.cat.categories)
    assert len(cats) == 5 and cats[0] == "100 to 20K" and cats[-1] == "80K to 100K"


def test_band_with_edges():
    out = band(pd.Series([0, 3, 6, 7, 12, 30]), edges=[0, 6, 12, 24])
    assert out.astype(str).tolist() == ["0-6", "0-6", "0-6", "6-12", "6-12", "12-30"]
