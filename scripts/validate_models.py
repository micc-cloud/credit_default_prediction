"""Model-output validation (model-review remediation R-05).

Recomputes everything the model reports claim, from the exported files
themselves, and fails loudly (exit non-zero) on any mismatch. Run after
notebook 03, locally and in CI:

    python scripts/validate_models.py

Checks:
  1. predictions file: 9,000 rows x 13 columns, unique IDs, 1,991
     defaults; every risk_score_* and the calibrated probability finite
     and in [0, 1]; y_pred_* == (risk_score_* >= 0.5).
  2. confusion matrices recomputed from predictions match
     reports/confusion_matrix.csv cell for cell.
  3. final-test metrics recomputed from predictions match the 70/30
     final-test rows of reports/model_results.csv (tolerance 1e-6);
     the calibrated row's metrics, Brier and log loss match too.
  4. calibration sanity: |mean calibrated probability - prevalence|
     < 0.03 and Spearman correlation between the calibration bins'
     mean predicted and observed rate > 0.9.
  5. synthetic stress test (direction only): 1,000 base rows sampled
     (seed 42) from the raw test rows; scenario A sets every PAY_* code
     to -1 (no delay), scenario B sets PAY_* = 2 and PAY_AMT* = 0
     (high delay, no repayment). Random Forest / HistGradientBoosting /
     XGBoost retrained on the train split must score B higher than A on
     average. Synthetic rows have no real future labels: this tests
     direction and robustness, not accuracy.

All model definitions come from src/models.py — the same module notebook
03 imports — so the validator cannot drift from the notebook.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from data_loading import assert_raw_schema, load_raw_tsv  # noqa: E402
from features import (  # noqa: E402
    CATEGORICAL_FEATURES, NUMERIC_FEATURES, assert_features_schema, build_features,
)
from models import CANDIDATES, CHAMPION_SLUG, RANDOM_STATE, THRESHOLD, compute_metrics  # noqa: E402

REPORTS = PROJECT_ROOT / "reports"
TOL = 1e-6
METRIC_COLS = ["AUC", "PR-AUC", "Recall (default)", "Precision (default)", "F1",
               "Accuracy", "Balanced accuracy", "Specificity", "Flag rate"]

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))
    return ok


def main():
    pred = pd.read_csv(REPORTS / "model_predictions.csv")
    cm_file = pd.read_csv(REPORTS / "confusion_matrix.csv")
    results = pd.read_csv(REPORTS / "model_results.csv")
    cal_table = pd.read_csv(REPORTS / "calibration_table.csv")

    slugs = [slug for _, (slug, _) in CANDIDATES.items()]
    expected_cols = (["ID", "y_true"]
                     + [c for s in slugs for c in (f"y_pred_{s}", f"risk_score_{s}")]
                     + [f"calibrated_probability_{CHAMPION_SLUG}"])

    print("== 1. Predictions file ==")
    check("predictions shape (9000, 13)", pred.shape == (9000, 13), f"got {pred.shape}")
    check("predictions columns", list(pred.columns) == expected_cols,
          f"got {list(pred.columns)}")
    check("ID unique", pred["ID"].is_unique)
    check("y_true defaults == 1991", int(pred["y_true"].sum()) == 1991,
          f"got {int(pred['y_true'].sum())}")
    score_cols = [f"risk_score_{s}" for s in slugs] + [f"calibrated_probability_{CHAMPION_SLUG}"]
    for c in score_cols:
        v = pred[c].to_numpy(dtype=float)
        check(f"{c} finite and in [0,1]",
              bool(np.all(np.isfinite(v)) and v.min() >= 0.0 and v.max() <= 1.0),
              f"min {v.min():.4f}, max {v.max():.4f}")
    for s in slugs:
        ok = bool(((pred[f"risk_score_{s}"] >= THRESHOLD).astype(int) == pred[f"y_pred_{s}"]).all())
        check(f"y_pred_{s} == (risk_score >= 0.5)", ok)

    print("\n== 2. Confusion matrices recomputed from predictions ==")
    cm_by_model = cm_file.set_index("Model")
    for name, (slug, _) in CANDIDATES.items():
        m = compute_metrics(pred["y_true"], pred[f"risk_score_{slug}"])
        row = cm_by_model.loc[name]
        ok = all(int(row[k]) == m[k] for k in ("TN", "FP", "FN", "TP"))
        check(f"confusion matrix {name}", ok,
              f"recomputed TN{m['TN']} FP{m['FP']} FN{m['FN']} TP{m['TP']} vs file "
              f"TN{int(row['TN'])} FP{int(row['FP'])} FN{int(row['FN'])} TP{int(row['TP'])}")

    print("\n== 3. Metrics recomputed vs model_results.csv (70/30 final-test rows) ==")
    def result_row(model, split_contains):
        sel = results[(results["Model"] == model)
                      & results["Split"].str.contains(split_contains, na=False)]
        assert len(sel) == 1, f"expected one row for {model} / {split_contains}, got {len(sel)}"
        return sel.iloc[0]

    def final_test_row(model):
        # The 70/30 final-test row (not the 80/20 "Final test" row, not the
        # calibrated row).
        sel = results[(results["Model"] == model)
                      & results["Split"].str.contains("70/30", na=False)
                      & results["Split"].str.contains("Final test", na=False)
                      & ~results["Split"].str.contains("calibrated", na=False)]
        assert len(sel) == 1, f"expected one 70/30 final-test row for {model}, got {len(sel)}"
        return sel.iloc[0]

    for name, (slug, _) in CANDIDATES.items():
        m = compute_metrics(pred["y_true"], pred[f"risk_score_{slug}"])
        row = final_test_row(name)
        diffs = {c: abs(float(row[c]) - m[c]) for c in METRIC_COLS}
        worst = max(diffs, key=diffs.get)
        check(f"final-test metrics {name}", diffs[worst] <= TOL,
              f"max diff {diffs[worst]:.2e} on {worst}")

    cal_col = f"calibrated_probability_{CHAMPION_SLUG}"
    cal_m = compute_metrics(pred["y_true"], pred[cal_col])
    cal_row = result_row("HistGradientBoosting (calibrated, isotonic)", "calibrated")
    diffs = {c: abs(float(cal_row[c]) - cal_m[c]) for c in METRIC_COLS + ["Brier", "Log loss"]}
    worst = max(diffs, key=diffs.get)
    check("calibrated row metrics + Brier/log loss", diffs[worst] <= TOL,
          f"max diff {diffs[worst]:.2e} on {worst}; Brier {cal_m['Brier']:.4f}, "
          f"log loss {cal_m['Log loss']:.4f}")

    print("\n== 4. Calibration sanity ==")
    prevalence = float(pred["y_true"].mean())
    mean_cal = float(pred[cal_col].mean())
    check("|mean calibrated probability - prevalence| < 0.03",
          abs(mean_cal - prevalence) < 0.03,
          f"mean calibrated {mean_cal:.4f}, prevalence {prevalence:.4f}")
    check("calibration table has 10 bins summing to 9,000",
          len(cal_table) == 10 and int(cal_table["count"].sum()) == 9000,
          f"bins {len(cal_table)}, count sum {int(cal_table['count'].sum())}")
    spear = cal_table["mean_predicted"].corr(cal_table["observed_rate"], method="spearman")
    check("calibration bins Spearman(mean predicted, observed rate) > 0.9",
          spear > 0.9, f"Spearman {spear:.4f}")

    print("\n== 5. Synthetic stress test (direction only, no accuracy claim) ==")
    raw = load_raw_tsv(PROJECT_ROOT / "raw data" / "Default of Credit Card Clients.tsv")
    assert_raw_schema(raw)
    feats = build_features(raw)
    assert_features_schema(feats)
    X = feats[list(NUMERIC_FEATURES) + list(CATEGORICAL_FEATURES)].copy()
    y = feats["default_payment_next_month"]
    X_train, X_test, y_train, y_test, id_train, id_test = train_test_split(
        X, y, feats["ID"], test_size=0.30, stratify=y, random_state=RANDOM_STATE)
    check("stress-test split IDs match predictions IDs",
          set(id_test.astype(int)) == set(pred["ID"].astype(int)),
          f"test IDs {len(id_test)}")

    rng = np.random.default_rng(42)
    test_raw = raw[raw["ID"].isin(set(id_test.astype(int)))].reset_index(drop=True)
    base_idx = rng.choice(len(test_raw), size=1000, replace=False)
    base = test_raw.iloc[base_idx].copy()
    pay_cols = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
    pay_amt_cols = [f"PAY_AMT{i}" for i in range(1, 7)]
    scen_a = base.copy()
    scen_a[pay_cols] = -1
    scen_b = base.copy()
    scen_b[pay_cols] = 2
    scen_b[pay_amt_cols] = 0
    feat_cols = list(NUMERIC_FEATURES) + list(CATEGORICAL_FEATURES)
    X_a = build_features(scen_a)[feat_cols]
    X_b = build_features(scen_b)[feat_cols]

    for name in ("Random Forest", "HistGradientBoosting", "XGBoost"):
        _, builder = CANDIDATES[name]
        pipe, fit_params, _ = builder(y_train)
        pipe.fit(X_train, y_train, **fit_params)
        score_a = pipe.predict_proba(X_a)[:, 1]
        score_b = pipe.predict_proba(X_b)[:, 1]
        win_rate = float(np.mean(score_b > score_a))
        check(f"stress direction {name}: mean(B) > mean(A)",
              float(score_b.mean()) > float(score_a.mean()),
              f"mean A (no delay) {score_a.mean():.4f}, mean B (high delay) {score_b.mean():.4f}, "
              f"paired win rate {win_rate:.3f}")
    print("NOTE: synthetic scenario rows have no real future labels. This test "
          "checks direction and robustness of the scores only — it does not "
          "measure accuracy and must not be quoted as performance evidence.")

    print("\n== Summary ==")
    fails = [r for r in RESULTS if not r[1]]
    print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed")
    if fails:
        print("FAILED checks:")
        for name, _, detail in fails:
            print(f"  - {name}: {detail}")
        return 1
    print("All model validation checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
