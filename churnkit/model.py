"""Churn models: train, compare, explain.

Two models are compared with stratified k-fold cross-validation:

* **Logistic regression** - simple, stable and easy to explain.
* **Gradient boosting** - catches non-linear effects and interactions.

Every customer gets an *out-of-fold* churn score: the score comes from a model
that never saw that customer during training, so the scores (and everything
built on them, like the targeting backtest) are honest estimates of how the
model performs on new customers.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .data import Dataset

METRIC_LABELS = {"roc_auc": "ROC-AUC", "pr_auc": "PR-AUC"}


def _estimators(random_state: int) -> dict:
    return {
        "Logistic regression": LogisticRegression(max_iter=3000),
        "Gradient boosting": HistGradientBoostingClassifier(
            learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=40,
            l2_regularization=1.0, random_state=random_state,
        ),
    }


def build_pipeline(ds: Dataset, estimator) -> Pipeline:
    numeric = Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())])
    categorical = Pipeline([
        ("impute", SimpleImputer(strategy="constant", fill_value="Missing")),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    prep = ColumnTransformer(
        [("num", numeric, ds.numeric), ("cat", categorical, ds.categorical)],
        remainder="drop",
    )
    return Pipeline([("prep", prep), ("model", estimator)])


@dataclass
class ModelResults:
    metrics: pd.DataFrame                 # one row per model
    scores: dict[str, np.ndarray]         # out-of-fold churn scores per model
    roc: dict[str, tuple[np.ndarray, np.ndarray]]
    best: str
    importance: pd.DataFrame              # feature, auc_drop, auc_drop_std
    fitted: Pipeline                      # best model refit on all customers
    notes: dict = field(default_factory=dict)

    @property
    def best_scores(self) -> np.ndarray:
        return self.scores[self.best]


def top_decile_lift(y: np.ndarray, score: np.ndarray) -> float:
    n = max(1, int(round(len(y) * 0.10)))
    top = np.argsort(-score, kind="stable")[:n]
    return float(y[top].mean() / y.mean()) if y.mean() else float("nan")


def evaluate(ds: Dataset, cfg: dict) -> ModelResults:
    m = cfg["model"]
    rs, folds = int(m["random_state"]), int(m["folds"])
    X, y = ds.df[ds.features], ds.y.to_numpy()
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=rs)

    rows, scores, roc = [], {}, {}
    for name, est in _estimators(rs).items():
        pipe = build_pipeline(ds, est)
        p = cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]
        scores[name] = p
        fpr, tpr, _ = roc_curve(y, p)
        roc[name] = (fpr, tpr)
        rows.append({
            "model": name,
            "roc_auc": roc_auc_score(y, p),
            "pr_auc": average_precision_score(y, p),
            "brier": brier_score_loss(y, p),
            "top_decile_lift": top_decile_lift(y, p),
        })
    metrics = pd.DataFrame(rows)
    best = metrics.sort_values(m["selection_metric"], ascending=False).iloc[0]["model"]

    # Which features matter: shuffle one column at a time on held-out customers
    # and measure how much ROC-AUC drops. Works the same for any model.
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, stratify=y, random_state=rs)
    pipe = build_pipeline(ds, _estimators(rs)[best]).fit(X_tr, y_tr)
    imp = permutation_importance(pipe, X_te, y_te, scoring="roc_auc", n_repeats=10,
                                 random_state=rs, n_jobs=1)
    importance = pd.DataFrame({
        "feature": ds.features,
        "auc_drop": imp.importances_mean,
        "auc_drop_std": imp.importances_std,
    }).sort_values("auc_drop", ascending=False).reset_index(drop=True)

    fitted = build_pipeline(ds, _estimators(rs)[best]).fit(X, y)
    notes = {"folds": folds, "holdout_auc": float(roc_auc_score(y_te, pipe.predict_proba(X_te)[:, 1]))}
    return ModelResults(metrics=metrics, scores=scores, roc=roc, best=best,
                        importance=importance, fitted=fitted, notes=notes)
