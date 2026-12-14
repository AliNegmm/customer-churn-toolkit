"""Read and check a churnkit YAML config.

Every setting has a sensible default, so a config only needs the ``data`` block:
the file path, the customer id column and the churn column. Paths are relative
to the folder you run the command from.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "project": {"name": "Customer churn analysis", "description": ""},
    "data": {
        "path": None,
        "id_column": None,
        "target_column": None,
        "positive_label": "Yes",
        "revenue_column": None,
        "tenure_column": None,
        "numeric_columns": [],
        "categorical_columns": [],
        "exclude_columns": [],
    },
    "business": {
        "currency": "USD",
        "periods_per_year": 12,
        "gross_margin": 0.60,
        "retention_offer_cost": 40.0,
        "offer_success_rate": 0.30,
        "value_horizon_periods": 12,
    },
    "analysis": {
        "tenure_bands": None,
        "tenure_label": None,
        "segment_charts": 4,
        "min_segment_share": 0.02,
        "max_categories": 30,
    },
    "model": {"folds": 5, "random_state": 42, "selection_metric": "roc_auc"},
    "output": {"dir": "reports", "figures": True, "powerbi": True, "web": None},
}

REQUIRED_DATA_KEYS = ("path", "id_column", "target_column")
SELECTION_METRICS = ("roc_auc", "pr_auc")


class ConfigError(ValueError):
    """Raised when a config is missing something or has an impossible value."""


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    return validate(raw)


def validate(raw: dict) -> dict:
    cfg = _merge(DEFAULTS, raw)
    missing = [k for k in REQUIRED_DATA_KEYS if not cfg["data"].get(k)]
    if missing:
        raise ConfigError("The data block needs: " + ", ".join(f"data.{k}" for k in missing))

    b = cfg["business"]
    for key in ("gross_margin", "offer_success_rate"):
        if not 0 <= float(b[key]) <= 1:
            raise ConfigError(f"business.{key} must be between 0 and 1 (got {b[key]}).")
    for key in ("retention_offer_cost", "value_horizon_periods", "periods_per_year"):
        if float(b[key]) < 0:
            raise ConfigError(f"business.{key} cannot be negative (got {b[key]}).")

    m = cfg["model"]
    if m["selection_metric"] not in SELECTION_METRICS:
        raise ConfigError(f"model.selection_metric must be one of {SELECTION_METRICS}.")
    if int(m["folds"]) < 2:
        raise ConfigError("model.folds must be at least 2.")

    bands = cfg["analysis"].get("tenure_bands")
    if bands is not None and (len(bands) < 2 or sorted(bands) != list(bands)):
        raise ConfigError("analysis.tenure_bands must be an increasing list with at least 2 edges.")

    for key in ("numeric_columns", "categorical_columns", "exclude_columns"):
        cfg["data"][key] = list(cfg["data"].get(key) or [])
    return cfg
