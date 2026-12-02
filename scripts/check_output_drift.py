"""Output drift check (model-review remediation R-02).

Compares the committed reports (snapshotted before the notebooks run)
against the freshly regenerated reports, and fails (exit non-zero) if
they drift apart beyond tolerance. This is what makes "the committed
outputs match the code" an enforced property instead of a hope.

Usage (CI does exactly this):
    mkdir -p /tmp/committed_reports && cp reports/*.csv /tmp/committed_reports/
    ... run notebooks 01-03 ...
    python scripts/check_output_drift.py /tmp/committed_reports reports

Tolerances and why:
- model_results.csv metrics: absolute tolerance 1e-4. Metrics are
  aggregates over 9,000 rows; regenerating on the reference platform
  (GitHub Actions, scikit-learn 1.6.1) reproduces them to float noise.
  1e-4 absorbs cross-platform BLAS/threading noise while still catching
  any real change in code, data or library behaviour.
- confusion_matrix.csv counts: exact. Counts are integers; there is no
  legitimate reason for them to move by even one client unless a score
  crossed the 0.5 threshold, which the score tolerance below bounds.
- model_predictions.csv scores (risk_score_* and the calibrated
  probability): max absolute difference < 1e-3. Individual tree-ensemble
  scores can shift slightly across platforms (different BLAS, thread
  counts, CPU instruction paths); 1e-3 is far above that noise and far
  below any change that would alter conclusions. IDs, y_true and
  y_pred_* must match exactly.
- calibration_table.csv: numeric tolerance 1e-4, counts exact.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

METRIC_TOL = 1e-4
SCORE_TOL = 1e-3
METRIC_COLS = ["AUC", "PR-AUC", "Recall (default)", "Precision (default)", "F1",
               "Accuracy", "Balanced accuracy", "Specificity", "Flag rate",
               "Brier", "Log loss"]

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))
    return ok


def main():
    if len(sys.argv) < 2:
        print("usage: python scripts/check_output_drift.py <snapshot_dir> [current_dir]")
        return 2
    snap = Path(sys.argv[1])
    cur = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("reports")

    print("== model_results.csv ==")
    a = pd.read_csv(snap / "model_results.csv")
    b = pd.read_csv(cur / "model_results.csv")
    keys_a = set(zip(a["Model"], a["Split"]))
    keys_b = set(zip(b["Model"], b["Split"]))
    check("same (Model, Split) rows", keys_a == keys_b,
          f"snapshot {len(a)} rows, current {len(b)} rows")
    merged = a.merge(b, on=["Model", "Split"], suffixes=("_snap", "_cur"))
    worst, worst_where = 0.0, ""
    for c in METRIC_COLS:
        x, yv = merged[f"{c}_snap"], merged[f"{c}_cur"]
        both_nan = x.isna() & yv.isna()
        diff = (x - yv).abs()
        bad = (~both_nan) & (x.isna() | yv.isna() | (diff > METRIC_TOL))
        if bad.any():
            i = int(diff[bad].idxmax())
            worst, worst_where = float(diff.loc[i]), f"{merged.loc[i, 'Model']} / {merged.loc[i, 'Split']} / {c}"
        elif diff.notna().any() and float(diff.max()) > worst:
            worst = float(diff.max())
            worst_where = f"{c} (within tolerance)"
    check(f"metrics within {METRIC_TOL:g}", worst <= METRIC_TOL,
          f"max diff {worst:.2e} ({worst_where})")

    print("\n== confusion_matrix.csv ==")
    a = pd.read_csv(snap / "confusion_matrix.csv").set_index("Model")
    b = pd.read_csv(cur / "confusion_matrix.csv").set_index("Model")
    check("same models", set(a.index) == set(b.index))
    exact = all(int(a.loc[m, k]) == int(b.loc[m, k])
                for m in a.index for k in ("TN", "FP", "FN", "TP"))
    check("counts exact", exact)

    print("\n== model_predictions.csv ==")
    a = pd.read_csv(snap / "model_predictions.csv")
    b = pd.read_csv(cur / "model_predictions.csv")
    check("same shape", a.shape == b.shape, f"snapshot {a.shape}, current {b.shape}")
    check("same columns", list(a.columns) == list(b.columns))
    check("ID order identical", bool((a["ID"].to_numpy() == b["ID"].to_numpy()).all()))
    check("y_true identical", bool((a["y_true"].to_numpy() == b["y_true"].to_numpy()).all()))
    for c in a.columns:
        if c.startswith("y_pred_"):
            check(f"{c} identical", bool((a[c].to_numpy() == b[c].to_numpy()).all()))
        elif c.startswith("risk_score_") or c.startswith("calibrated_probability_"):
            d = float(np.max(np.abs(a[c].to_numpy(dtype=float) - b[c].to_numpy(dtype=float))))
            check(f"{c} max abs diff < {SCORE_TOL:g}", d < SCORE_TOL, f"max diff {d:.2e}")

    print("\n== calibration_table.csv ==")
    a = pd.read_csv(snap / "calibration_table.csv")
    b = pd.read_csv(cur / "calibration_table.csv")
    check("same shape", a.shape == b.shape, f"snapshot {a.shape}, current {b.shape}")
    check("counts exact", bool((a["count"].to_numpy() == b["count"].to_numpy()).all()))
    worst = 0.0
    for c in ("bin_min", "bin_max", "mean_predicted", "observed_rate"):
        worst = max(worst, float(np.max(np.abs(a[c].to_numpy(dtype=float)
                                               - b[c].to_numpy(dtype=float)))))
    check(f"calibration values within {METRIC_TOL:g}", worst <= METRIC_TOL,
          f"max diff {worst:.2e}")

    print("\n== Summary ==")
    fails = [r for r in RESULTS if not r[1]]
    print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} drift checks passed")
    if fails:
        print("DRIFT DETECTED:")
        for name, _, detail in fails:
            print(f"  - {name}: {detail}")
        return 1
    print("No output drift.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
