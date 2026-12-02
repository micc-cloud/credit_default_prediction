"""Shared model definitions for notebook 03 and scripts/validate_models.py.

Single source of truth for the preprocessing pipeline, the five candidates
and the metric computations, so the notebook, the validator and any future
consumer cannot drift apart (model-review remediation R-05).

Conventions (unchanged from notebook 02/03):
- Preprocessing: numeric median imputation + StandardScaler; categorical
  OneHotEncoder(drop="first"). Fitted inside CV folds via Pipeline.
- Balancing parameters (sample weights, scale_pos_weight) are always
  computed from training labels handed to the builder — never hardcoded,
  never from test labels.
- Uncalibrated outputs are **risk scores**: they rank clients but are not
  frequencies. Only the calibrated champion output
  (``calibrated_probability_hist_gradient_boosting``) is a frequency
  estimate. See notebook 03, calibration section.
"""

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from features import CATEGORICAL_FEATURES, NUMERIC_FEATURES

RANDOM_STATE = 42
THRESHOLD = 0.5

NUMERIC_FEATURE_LIST = list(NUMERIC_FEATURES)
CATEGORICAL_FEATURE_LIST = list(CATEGORICAL_FEATURES)


def make_pipeline(estimator):
    """Shared preprocessing + estimator pipeline (identical to notebook 02)."""
    return Pipeline([
        ("preprocess", ColumnTransformer([
            ("num", Pipeline([
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
            ]), NUMERIC_FEATURE_LIST),
            ("cat", OneHotEncoder(drop="first", handle_unknown="ignore",
                                  sparse_output=False),
             CATEGORICAL_FEATURE_LIST),
        ])),
        ("clf", estimator),
    ])


def balanced_sample_weights(y):
    """Balanced sample weights w = n / (2 * n_class), from the labels given.

    Returns (weights array aligned with y, {class: weight} dict).
    """
    y_arr = np.asarray(y)
    classes, counts = np.unique(y_arr, return_counts=True)
    n = len(y_arr)
    w_by_class = {int(c): float(n / (2 * cnt)) for c, cnt in zip(classes, counts)}
    w = np.array([w_by_class[int(v)] for v in y_arr], dtype=float)
    return w, w_by_class


def build_logistic_baseline(y_for_params):
    est = LogisticRegression(max_iter=1000, class_weight=None,
                             random_state=RANDOM_STATE)
    return make_pipeline(est), {}, "no class weight"


def build_logistic_balanced(y_for_params):
    est = LogisticRegression(max_iter=1000, class_weight="balanced",
                             random_state=RANDOM_STATE)
    return make_pipeline(est), {}, "class_weight='balanced'"


def build_random_forest(y_for_params):
    est = RandomForestClassifier(n_estimators=300, class_weight="balanced",
                                 random_state=RANDOM_STATE, n_jobs=-1)
    return make_pipeline(est), {}, "class_weight='balanced'"


def build_hist_gradient_boosting(y_for_params):
    est = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05,
                                         max_leaf_nodes=31,
                                         random_state=RANDOM_STATE)
    w, w_by_class = balanced_sample_weights(y_for_params)
    return make_pipeline(est), {"clf__sample_weight": w}, f"sample weights {w_by_class}"


def build_xgboost(y_for_params):
    y_arr = np.asarray(y_for_params)
    neg = int((y_arr == 0).sum())
    pos = int((y_arr == 1).sum())
    spw = neg / pos
    est = XGBClassifier(
        n_estimators=300, max_depth=5, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8, eval_metric="logloss",
        scale_pos_weight=spw, random_state=RANDOM_STATE, n_jobs=-1)
    return make_pipeline(est), {}, f"scale_pos_weight={spw:.4f} (neg {neg:,} / pos {pos:,})"


# Display name -> (column slug, builder). Builders take the labels they may
# use for balancing parameters and return (pipeline, fit_params, note).
CANDIDATES = {
    "Logistic regression (baseline)": ("logistic_baseline", build_logistic_baseline),
    "Logistic regression (class_weight=balanced)": ("logistic_balanced", build_logistic_balanced),
    "Random Forest": ("random_forest", build_random_forest),
    "HistGradientBoosting": ("hist_gradient_boosting", build_hist_gradient_boosting),
    "XGBoost": ("xgboost", build_xgboost),
}

CHAMPION_NAME = "HistGradientBoosting"
CHAMPION_SLUG = "hist_gradient_boosting"


class BalancedHistGB(ClassifierMixin, BaseEstimator):
    """HistGradientBoosting with balanced sample weights, as one estimator.

    Wraps the shared preprocessing pipeline + HistGradientBoostingClassifier
    and computes balanced sample weights from the ``y`` passed to ``fit``.
    This is what makes CalibratedClassifierCV safe here: each calibration
    fold clones this estimator and fits it on that fold's training labels
    only, so the weights never see held-out or test labels.
    """

    def __init__(self, max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                 random_state=RANDOM_STATE):
        self.max_iter = max_iter
        self.learning_rate = learning_rate
        self.max_leaf_nodes = max_leaf_nodes
        self.random_state = random_state

    def fit(self, X, y):
        y_arr = np.asarray(y)
        self.classes_ = np.unique(y_arr)
        est = HistGradientBoostingClassifier(
            max_iter=self.max_iter, learning_rate=self.learning_rate,
            max_leaf_nodes=self.max_leaf_nodes, random_state=self.random_state)
        self.pipeline_ = make_pipeline(est)
        w, _ = balanced_sample_weights(y_arr)
        self.pipeline_.fit(X, y_arr, clf__sample_weight=w)
        return self

    def predict_proba(self, X):
        return self.pipeline_.predict_proba(X)

    def predict(self, X):
        return self.pipeline_.predict(X)


def confusion_counts(y_true, y_pred):
    """TN / FP / FN / TP with labels fixed to [0, 1]."""
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {"TN": int(tn), "FP": int(fp), "FN": int(fn), "TP": int(tp)}


def compute_metrics(y_true, score, threshold=THRESHOLD):
    """Final-test metric set at a fixed threshold on the given score.

    ``score`` is a raw risk score for the five candidates, or a calibrated
    probability for the calibrated champion row. Returns every metric that
    model_results.csv reports for final-test rows.
    """
    y_true = np.asarray(y_true)
    score = np.asarray(score, dtype=float)
    y_pred = (score >= threshold).astype(int)
    cc = confusion_counts(y_true, y_pred)
    n = len(y_true)
    specificity = cc["TN"] / (cc["TN"] + cc["FP"]) if (cc["TN"] + cc["FP"]) > 0 else float("nan")
    return {
        "AUC": float(roc_auc_score(y_true, score)),
        "PR-AUC": float(average_precision_score(y_true, score)),
        "Recall (default)": float(recall_score(y_true, y_pred, zero_division=0)),
        "Precision (default)": float(precision_score(y_true, y_pred, zero_division=0)),
        "F1": float(f1_score(y_true, y_pred, zero_division=0)),
        "Accuracy": float(accuracy_score(y_true, y_pred)),
        "Balanced accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "Specificity": float(specificity),
        "Flag rate": float((cc["TP"] + cc["FP"]) / n),
        "Brier": float(brier_score_loss(y_true, score)),
        "Log loss": float(log_loss(y_true, score, labels=[0, 1])),
        **cc,
    }
