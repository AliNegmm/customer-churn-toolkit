"""Load a customer table, check it against the config, and clean it.

The output is a ``Dataset``: one row per customer, a 0/1 churn flag, and the
feature columns split into numeric and categorical. Everything that was changed
or dropped is counted in ``Dataset.quality`` so the report can say so.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .config import ConfigError

TARGET = "_churned"  # internal name for the 0/1 churn flag


@dataclass
class Dataset:
    df: pd.DataFrame
    id_col: str
    numeric: list[str]
    categorical: list[str]
    revenue: str | None = None
    tenure: str | None = None
    quality: dict = field(default_factory=dict)

    @property
    def y(self) -> pd.Series:
        return self.df[TARGET]

    @property
    def features(self) -> list[str]:
        return self.numeric + self.categorical


def read_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Data file not found: {path}")
    name = path.name.lower()
    if name.endswith((".csv", ".csv.gz", ".txt")):
        return pd.read_csv(path, low_memory=False)
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(path)
    if name.endswith(".parquet"):
        return pd.read_parquet(path)
    raise ConfigError(f"Unsupported file type: {path.name} (use .csv, .csv.gz, .xlsx or .parquet)")


def _is_blank(s: pd.Series) -> pd.Series:
    return s.isna() | s.astype(str).str.strip().eq("")


def _mostly_numeric(s: pd.Series, threshold: float = 0.95) -> bool:
    filled = s[~_is_blank(s)]
    if filled.empty:
        return False
    return pd.to_numeric(filled, errors="coerce").notna().mean() >= threshold


def infer_columns(df: pd.DataFrame, skip: set[str], max_categories: int) -> tuple[list, list, dict]:
    """Split columns into numeric and categorical; report what was left out and why."""
    numeric, categorical, dropped = [], [], {}
    for col in df.columns:
        if col in skip:
            continue
        s = df[col]
        n_unique = s.nunique(dropna=True)
        if n_unique <= 1:
            dropped[col] = "only one value"
        elif pd.api.types.is_bool_dtype(s):
            categorical.append(col)
        elif pd.api.types.is_numeric_dtype(s) or _mostly_numeric(s):
            (categorical if n_unique <= 2 else numeric).append(col)
        elif n_unique <= max_categories:
            categorical.append(col)
        else:
            dropped[col] = f"text with {n_unique} different values (looks like an id or free text)"
    return numeric, categorical, dropped


def to_flag(s: pd.Series, positive_label) -> pd.Series:
    """Turn the churn column into 1 (churned) / 0 (stayed); missing stays missing."""
    if pd.api.types.is_bool_dtype(s):
        return s.astype("Int64")
    if pd.api.types.is_numeric_dtype(s) and set(s.dropna().unique()) <= {0, 1}:
        return s.astype("Int64")
    text = s.astype(str).str.strip().str.lower()
    flag = text.eq(str(positive_label).strip().lower()).astype("Int64")
    flag[_is_blank(s)] = pd.NA
    return flag


def clean_features(df: pd.DataFrame, numeric: list[str], categorical: list[str]) -> tuple[pd.DataFrame, dict, dict]:
    """Numbers to numbers (bad values become missing), categories to tidy text ('Missing' if blank)."""
    df = df.copy()
    numeric_missing, categorical_missing = {}, {}
    for col in numeric:
        blank = _is_blank(df[col])
        df[col] = pd.to_numeric(df[col], errors="coerce")
        n_missing = int(df[col].isna().sum())
        if n_missing:
            numeric_missing[col] = {
                "missing": n_missing, "blank": int(blank.sum()), "not_a_number": n_missing - int(blank.sum())
            }
    for col in categorical:
        blank = _is_blank(df[col])
        if blank.any():
            categorical_missing[col] = int(blank.sum())
        df[col] = df[col].astype(str).str.strip().where(~blank, "Missing").astype(object)
    return df, numeric_missing, categorical_missing


def prepare(cfg: dict, df: pd.DataFrame | None = None) -> Dataset:
    d, a = cfg["data"], cfg["analysis"]
    if df is None:
        df = read_table(d["path"])
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    id_col, target_col = d["id_column"], d["target_column"]
    revenue, tenure = d.get("revenue_column"), d.get("tenure_column")
    named = [id_col, target_col, revenue, tenure, *d["numeric_columns"], *d["categorical_columns"]]
    missing = [c for c in named if c and c not in df.columns]
    if missing:
        raise ConfigError(
            f"These columns are in the config but not in the data: {missing}. "
            f"Columns in the file: {list(df.columns)}"
        )

    quality: dict = {"rows_in": int(len(df))}

    dup = df[id_col].duplicated(keep="first")
    quality["duplicate_ids_removed"] = int(dup.sum())
    df = df[~dup]

    flag = to_flag(df[target_col], d["positive_label"])
    if flag.fillna(0).sum() == 0:
        values = df[target_col].dropna().astype(str).unique()[:10].tolist()
        raise ConfigError(
            f"No churned customers found: data.positive_label '{d['positive_label']}' "
            f"never appears in '{target_col}'. Values in that column include: {values}"
        )
    quality["missing_target_removed"] = int(flag.isna().sum())
    df = df[flag.notna()].copy()
    df[TARGET] = flag[flag.notna()].astype(int).to_numpy()

    skip = {id_col, target_col, TARGET, *d["exclude_columns"]}
    if d["numeric_columns"] or d["categorical_columns"]:
        numeric, categorical = list(d["numeric_columns"]), list(d["categorical_columns"])
        dropped = {}
    else:
        numeric, categorical, dropped = infer_columns(df, skip, int(a["max_categories"]))
    for col in (revenue, tenure):
        if col and col not in numeric and col not in skip:
            categorical = [c for c in categorical if c != col]
            numeric.append(col)

    df, quality["numeric_missing"], quality["categorical_missing"] = clean_features(df, numeric, categorical)

    if revenue:
        n_bad = int(df[revenue].isna().sum())
        quality["revenue_missing_set_to_zero"] = n_bad
        df[revenue] = df[revenue].fillna(0.0)

    quality.update(
        rows_out=int(len(df)),
        numeric_columns=numeric,
        categorical_columns=categorical,
        columns_left_out=dropped,
        churn_rate=float(df[TARGET].mean()),
    )
    keep = [id_col, TARGET, *numeric, *categorical]
    return Dataset(df=df[keep].reset_index(drop=True), id_col=id_col, numeric=numeric,
                   categorical=categorical, revenue=revenue, tenure=tenure, quality=quality)


def tenure_band_labels(edges: list[float]) -> list[str]:
    return [f"{lo:g}-{hi:g}" for lo, hi in zip(edges[:-1], edges[1:])]


def fmt_num(v: float) -> str:
    """Short, readable number for band labels: 7, 0.25, 1.5K, 68K, 1.7M."""
    a = abs(v)
    if a >= 1e6:
        return f"{v / 1e6:.1f}M"
    if a >= 1e4:
        return f"{v / 1e3:.0f}K"
    if a >= 1e3:
        return f"{v / 1e3:.1f}K"
    if float(v).is_integer():
        return f"{int(v)}"
    return f"{v:.3g}"


def _ordered(values: pd.Series, labels: list[str], index) -> pd.Series:
    return pd.Series(pd.Categorical(values, categories=labels, ordered=True), index=index)


def band(series: pd.Series, edges: list[float] | None = None, q: int = 5) -> pd.Series:
    """Cut a numeric column into ordered bands.

    * given ``edges`` -> those bands (e.g. tenure 0-6, 6-12, ...)
    * 8 or fewer distinct values -> one band per value (e.g. products held 1, 2, 3, 4)
    * otherwise -> five equal-sized groups, labelled by the smallest and largest value inside
    """
    s = series.astype(float)
    if edges:
        edges = list(edges)
        if s.max() > edges[-1]:
            edges[-1] = float(s.max())
        return pd.cut(s, bins=edges, labels=tenure_band_labels(edges), include_lowest=True)
    values = np.sort(s.dropna().unique())
    if len(values) <= 8:
        labels = [fmt_num(v) for v in values]
        if len(set(labels)) == len(labels):
            return _ordered(s.map(dict(zip(values, labels))), labels, s.index)
    try:
        codes = pd.qcut(s, q=q, duplicates="drop").cat.codes
    except ValueError:
        return _ordered(pd.Series(np.where(s.isna(), None, "All"), index=s.index), ["All"], s.index)
    labels, mapping = [], {}
    for code in sorted(c for c in codes.unique() if c >= 0):
        part = s[codes == code]
        label = f"{fmt_num(part.min())} to {fmt_num(part.max())}"
        while label in labels:
            label += " "
        labels.append(label)
        mapping[code] = label
    return _ordered(codes.map(mapping), labels, s.index)
