"""Prepare the Power BI data layer (Stage 3, Week 3).

Generates four Power BI-ready tables in powerbi/data/ from the existing
project outputs. Re-runnable and deterministic; exits non-zero if any
reconciliation assert fails. Run locally and in CI:

    python scripts/prepare_powerbi_data.py

Tables:
  customers.csv          30,000 rows — P1/P2 fields from credit_features.csv
                         plus grouping columns (definitions below).
  predictions.csv         9,000 rows — reports/model_predictions.csv verbatim
                         plus score_decile (1 = highest calibrated
                         probability), score_decile_label, and risk_zone
                         (approved three-zone classification: Pass < 0.14,
                         Watchlist 0.14-0.50, Flag >= 0.50; 0.14 is the 5:1
                         cost-optimal threshold) with risk_zone_sort.
  model_results_long.csv  reports/model_results.csv melted to
                         (Model, Split, Metric, Value) for P3 visuals.
  threshold_table.csv     91 rows — thresholds 0.05..0.95 (step 0.01) on the
                         champion's calibrated probability: TP/FP/FN/TN,
                         recall, precision, F1, flag rate, and cost at
                         FN:FP ratios 1:1, 5:1 and 10:1, with marker columns
                         for the 0.5 default, the F1-maximum threshold and
                         the three cost-optimal thresholds.

Grouping definitions (consistent with notebook 01 EDA):
  limit_quartile     pd.qcut(LIMIT_BAL, 4) — edges 50,000 / 140,000 /
                     240,000 TWD (notebook 01, section 4). Labels carry the
                     edges; limit_quartile_sort gives display order.
  utilisation_band   pd.qcut(utilisation_1, 4) — edges 0.022 / 0.314 /
                     0.830 (notebook 01, section 8).
  age_band           5-year bands matching notebook 01's age histogram bins
                     (range(20, 81, 5)), sparse tail collapsed: 20-24,
                     25-29, 30-34, 35-39, 40-44, 45-49, 50-54, 55+.
  max_delay_group    max_delay_6m grouped as 0 / 1 / 2 / 3+.
  pay_ratio_band     pay_ratio_avg bands: missing (denominator <= 0, ratio
                     undefined), 0, (0, 0.1], (0.1, 0.5], (0.5, 1], > 1.

Score deciles use the same ranking as the calibration table in notebook 03
(stable ascending argsort of calibrated probability, equal counts of 900),
so decile 1 (highest risk) is exactly calibration bin 10.

Nothing here changes any existing output number: every table is asserted
against its source (row counts, default totals 6,636 / 1,991, EDA group
rates, calibrated 0.5-threshold metrics).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from features import assert_features_schema  # noqa: E402
from models import CHAMPION_SLUG, compute_metrics  # noqa: E402

REPORTS = PROJECT_ROOT / "reports"
OUT_DIR = PROJECT_ROOT / "powerbi" / "data"
TARGET = "default_payment_next_month"
CAL_COL = f"calibrated_probability_{CHAMPION_SLUG}"


def check(name, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    print(f"{status}  {name}" + (f" — {detail}" if detail else ""))
    assert ok, f"{name}: {detail}"


def build_customers(features):
    cols = (["ID", "LIMIT_BAL", "SEX", "education_label", "marriage_label", "AGE"]
            + [f"BILL_AMT{i}" for i in range(1, 7)]
            + [f"PAY_AMT{i}" for i in range(1, 7)]
            + ["pay_0_delay_months", "pay_2_delay_months", "pay_3_delay_months",
               "pay_4_delay_months", "pay_5_delay_months", "pay_6_delay_months",
               "utilisation_1", "pay_ratio_1", "pay_ratio_avg", "max_delay_6m",
               "delay_months_cnt", "consecutive_delay", "bill_trend", TARGET])
    cust = features[cols].copy()

    # Credit-limit quartiles — notebook 01 section 4: pd.qcut(LIMIT_BAL, 4).
    q = pd.qcut(cust["LIMIT_BAL"], 4, duplicates="drop")
    edges = [int(iv.right) for iv in q.cat.categories]
    labels = [f"Q1 (<= {edges[0]:,})", f"Q2 ({edges[0]:,} - {edges[1]:,}]",
              f"Q3 ({edges[1]:,} - {edges[2]:,}]", f"Q4 (> {edges[2]:,})"]
    cust["limit_quartile"] = q.cat.rename_categories(labels).astype(str)
    cust["limit_quartile_sort"] = q.cat.codes + 1

    # Utilisation quartiles — notebook 01 section 8: pd.qcut(utilisation_1, 4).
    u = pd.qcut(cust["utilisation_1"], 4, duplicates="drop")
    uedges = [float(iv.right) for iv in u.cat.categories]
    ulabels = [f"Q1 (<= {uedges[0]:.3f})", f"Q2 ({uedges[0]:.3f} - {uedges[1]:.3f}]",
               f"Q3 ({uedges[1]:.3f} - {uedges[2]:.3f}]", f"Q4 (> {uedges[2]:.3f})"]
    cust["utilisation_band"] = u.cat.rename_categories(ulabels).astype(str)
    cust["utilisation_band_sort"] = u.cat.codes + 1

    # Age bands — 5-year bins as in notebook 01's age histogram, tail collapsed.
    age_bins = [19, 24, 29, 34, 39, 44, 49, 54, np.inf]
    age_labels = ["20-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54", "55+"]
    cust["age_band"] = pd.cut(cust["AGE"], bins=age_bins, labels=age_labels).astype(str)
    cust["age_band_sort"] = pd.cut(cust["AGE"], bins=age_bins, labels=False) + 1

    # Worst-delay group: 0 / 1 / 2 / 3+.
    cust["max_delay_group"] = np.where(cust["max_delay_6m"] >= 3, "3+",
                                       cust["max_delay_6m"].astype(str))
    cust["max_delay_group_sort"] = np.minimum(cust["max_delay_6m"], 3) + 1

    # Six-month repayment-ratio bands (missing = non-positive bill sum).
    def pay_band(v):
        if pd.isna(v):
            return "Missing (no positive bill)"
        if v == 0:
            return "0% repaid"
        if v <= 0.1:
            return "1-10% repaid"
        if v <= 0.5:
            return "11-50% repaid"
        if v <= 1.0:
            return "51-100% repaid"
        return "Over 100% repaid"

    band_order = ["Missing (no positive bill)", "0% repaid", "1-10% repaid",
                  "11-50% repaid", "51-100% repaid", "Over 100% repaid"]
    cust["pay_ratio_band"] = cust["pay_ratio_avg"].map(pay_band)
    cust["pay_ratio_band_sort"] = cust["pay_ratio_band"].map(
        {b: i + 1 for i, b in enumerate(band_order)})
    return cust


def build_predictions(pred):
    out = pred.copy()
    # Same ranking as notebook 03's calibration table: stable ascending
    # argsort, equal counts of 900. Decile 1 = highest calibrated probability.
    order = np.argsort(out[CAL_COL].to_numpy(), kind="stable")
    decile = np.empty(len(out), dtype=int)
    decile[order] = 10 - (np.arange(len(out)) // 900)
    out["score_decile"] = decile
    out["score_decile_label"] = np.where(
        decile == 1, "D1 (highest risk)",
        np.where(decile == 10, "D10 (lowest risk)", "D" + decile.astype(str)))
    # Approved three-zone classification (user approval 2026-12-03):
    # Pass < 0.14 | Watchlist 0.14-0.50 | Flag >= 0.50. The 0.14 boundary is
    # the 5:1 cost-optimal threshold (theory 1/(1+5) = 0.167).
    p = out[CAL_COL].to_numpy()
    out["risk_zone"] = np.where(p < 0.14, "Pass", np.where(p < 0.50, "Watchlist", "Flag"))
    out["risk_zone_sort"] = np.where(p < 0.14, 1, np.where(p < 0.50, 2, 3))
    return out


def build_threshold_table(pred):
    y = pred["y_true"].to_numpy()
    p = pred[CAL_COL].to_numpy()
    rows = []
    for t in np.round(np.arange(0.05, 0.95 + 1e-9, 0.01), 2):
        m = compute_metrics(y, p, threshold=float(t))
        rows.append({
            "threshold": float(t),
            "TP": m["TP"], "FP": m["FP"], "FN": m["FN"], "TN": m["TN"],
            "recall": m["Recall (default)"], "precision": m["Precision (default)"],
            "f1": m["F1"], "flag_rate": m["Flag rate"],
            "cost_fn_fp_1to1": m["FP"] + m["FN"],
            "cost_fn_fp_5to1": m["FP"] + 5 * m["FN"],
            "cost_fn_fp_10to1": m["FP"] + 10 * m["FN"],
        })
    tt = pd.DataFrame(rows)
    tt["is_default_threshold"] = tt["threshold"] == 0.50
    tt["is_max_f1"] = tt["f1"] == tt["f1"].max()
    tt["is_cost_optimal_1to1"] = tt["cost_fn_fp_1to1"] == tt["cost_fn_fp_1to1"].min()
    tt["is_cost_optimal_5to1"] = tt["cost_fn_fp_5to1"] == tt["cost_fn_fp_5to1"].min()
    tt["is_cost_optimal_10to1"] = tt["cost_fn_fp_10to1"] == tt["cost_fn_fp_10to1"].min()
    return tt


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    features = pd.read_csv(PROJECT_ROOT / "data" / "processed" / "credit_features.csv")
    assert_features_schema(features)
    pred_src = pd.read_csv(REPORTS / "model_predictions.csv")
    results_src = pd.read_csv(REPORTS / "model_results.csv")
    cal_table = pd.read_csv(REPORTS / "calibration_table.csv")

    print("== customers.csv ==")
    cust = build_customers(features)
    check("customers rows == 30,000", len(cust) == 30_000, f"got {len(cust)}")
    check("customers defaults == 6,636", int(cust[TARGET].sum()) == 6636,
          f"got {int(cust[TARGET].sum())}")
    check("customers ID unique", cust["ID"].is_unique)
    for g in ("limit_quartile", "utilisation_band", "age_band",
              "max_delay_group", "pay_ratio_band"):
        check(f"{g} covers all rows", int(cust[g].notna().sum()) == 30_000
              and cust[g].astype(str).str.len().min() > 0)
    lq = cust.groupby("limit_quartile_sort")[TARGET].mean().mul(100).round(1)
    check("limit-quartile default rates match EDA (31.8/24.7/17.3/14.0)",
          list(lq) == [31.8, 24.7, 17.3, 14.0], f"got {list(lq)}")
    ub = cust.groupby("utilisation_band_sort")[TARGET].mean().mul(100).round(1)
    check("utilisation-band default rates match EDA (21.0/15.8/25.1/26.5)",
          list(ub) == [21.0, 15.8, 25.1, 26.5], f"got {list(ub)}")
    cust.to_csv(OUT_DIR / "customers.csv", index=False)
    print(f"Saved {OUT_DIR / 'customers.csv'} ({len(cust):,} rows, {cust.shape[1]} columns)")

    print("\n== predictions.csv ==")
    pred = build_predictions(pred_src)
    check("predictions rows == 9,000", len(pred) == 9000, f"got {len(pred)}")
    check("predictions defaults == 1,991", int(pred["y_true"].sum()) == 1991,
          f"got {int(pred['y_true'].sum())}")
    check("source columns unchanged",
          pred[pred_src.columns].equals(pred_src))
    dec_counts = pred["score_decile"].value_counts()
    check("each decile has 900 rows", bool((dec_counts == 900).all()) and len(dec_counts) == 10,
          f"got {sorted(dec_counts.tolist())}")
    d1_rate = float(pred.loc[pred["score_decile"] == 1, "y_true"].mean())
    bin10_rate = float(cal_table.loc[cal_table["bin"] == 10, "observed_rate"].iloc[0])
    check("decile 1 default rate == calibration bin 10 observed rate",
          abs(d1_rate - bin10_rate) < 1e-9, f"{d1_rate:.4f} vs {bin10_rate:.4f}")
    zone_n = pred["risk_zone"].value_counts()
    check("risk-zone counts Pass/Watchlist/Flag == 4070/3866/1064",
          int(zone_n["Pass"]) == 4070 and int(zone_n["Watchlist"]) == 3866
          and int(zone_n["Flag"]) == 1064,
          f"got {zone_n.to_dict()}")
    zone_d = pred.groupby("risk_zone")["y_true"].sum()
    check("risk-zone defaults Pass/Watchlist/Flag == 338/940/713 (sum 1,991)",
          int(zone_d["Pass"]) == 338 and int(zone_d["Watchlist"]) == 940
          and int(zone_d["Flag"]) == 713,
          f"got {zone_d.to_dict()}")
    zone_r = pred.groupby("risk_zone_sort")["y_true"].mean().mul(100).round(1)
    check("risk-zone default rates == 8.3/24.3/67.0%",
          list(zone_r) == [8.3, 24.3, 67.0], f"got {list(zone_r)}")
    pred.to_csv(OUT_DIR / "predictions.csv", index=False)
    print(f"Saved {OUT_DIR / 'predictions.csv'} ({len(pred):,} rows, {pred.shape[1]} columns)")

    print("\n== model_results_long.csv ==")
    metric_cols = ["AUC", "PR-AUC", "Recall (default)", "Precision (default)", "F1",
                   "Accuracy", "Balanced accuracy", "Specificity", "Flag rate",
                   "Brier", "Log loss"]
    long = results_src.melt(id_vars=["Model", "Split"], value_vars=metric_cols,
                            var_name="Metric", value_name="Value").dropna(subset=["Value"])
    long = long.sort_values(["Model", "Split", "Metric"]).reset_index(drop=True)
    check("long rows == non-null metric cells (88)", len(long) == 88, f"got {len(long)}")
    champ_auc = float(long[(long["Model"] == "HistGradientBoosting")
                           & long["Split"].str.contains("selected model only, 70/30")
                           & (long["Metric"] == "AUC")]["Value"].iloc[0])
    src_auc = float(results_src[(results_src["Model"] == "HistGradientBoosting")
                                & results_src["Split"].str.contains("selected model only, 70/30")
                                ]["AUC"].iloc[0])
    check("champion test AUC matches source", abs(champ_auc - src_auc) < 1e-12,
          f"{champ_auc:.6f}")
    long.to_csv(OUT_DIR / "model_results_long.csv", index=False)
    print(f"Saved {OUT_DIR / 'model_results_long.csv'} ({len(long)} rows)")

    print("\n== threshold_table.csv ==")
    tt = build_threshold_table(pred_src)
    check("threshold rows == 91 (0.05-0.95 step 0.01)", len(tt) == 91, f"got {len(tt)}")
    check("TP+FN == 1,991 at every threshold", bool(((tt["TP"] + tt["FN"]) == 1991).all()))
    check("FP+TN == 7,009 at every threshold", bool(((tt["FP"] + tt["TN"]) == 7009).all()))
    m05 = compute_metrics(pred_src["y_true"], pred_src[CAL_COL], threshold=0.5)
    row05 = tt[tt["threshold"] == 0.50].iloc[0]
    check("threshold 0.50 row matches calibrated metrics",
          int(row05["TP"]) == m05["TP"] and int(row05["FP"]) == m05["FP"]
          and int(row05["FN"]) == m05["FN"] and int(row05["TN"]) == m05["TN"]
          and abs(float(row05["recall"]) - m05["Recall (default)"]) < 1e-9
          and abs(float(row05["precision"]) - m05["Precision (default)"]) < 1e-9,
          f"TP{int(row05['TP'])} FP{int(row05['FP'])} FN{int(row05['FN'])} TN{int(row05['TN'])}")
    tt.to_csv(OUT_DIR / "threshold_table.csv", index=False)
    print(f"Saved {OUT_DIR / 'threshold_table.csv'} ({len(tt)} rows)")
    print(f"  F1-max threshold: {float(tt.loc[tt['is_max_f1'], 'threshold'].iloc[0]):.2f} "
          f"(F1 {float(tt['f1'].max()):.4f})")
    print(f"  Cost-optimal 1:1 threshold: {float(tt.loc[tt['is_cost_optimal_1to1'], 'threshold'].iloc[0]):.2f} "
          f"(errors {int(tt['cost_fn_fp_1to1'].min()):,})")
    print(f"  Cost-optimal 5:1 threshold: {float(tt.loc[tt['is_cost_optimal_5to1'], 'threshold'].iloc[0]):.2f} "
          f"(cost {int(tt['cost_fn_fp_5to1'].min()):,})")
    print(f"  Cost-optimal 10:1 threshold: {float(tt.loc[tt['is_cost_optimal_10to1'], 'threshold'].iloc[0]):.2f} "
          f"(cost {int(tt['cost_fn_fp_10to1'].min()):,})")

    print("\n== Spec check numbers (for powerbi/report-spec.md) ==")
    print(f"Avg LIMIT_BAL: {cust['LIMIT_BAL'].mean():,.1f} | Avg AGE: {cust['AGE'].mean():.2f} "
          f"| Overall default rate: {cust[TARGET].mean() * 100:.2f}%")
    for g, s in [("education_label", None), ("age_band", "age_band_sort"),
                 ("max_delay_group", "max_delay_group_sort"), ("pay_ratio_band", "pay_ratio_band_sort")]:
        t = cust.groupby(g)[TARGET].agg(n="size", rate="mean").reset_index()
        if s:
            t = t.merge(cust[[g, s]].drop_duplicates(), on=g).sort_values(s)
        print(f"-- default rate by {g} --")
        print(t.assign(rate_pct=(t["rate"] * 100).round(1)).drop(columns=["rate"]).to_string(index=False))
    p0 = cust.groupby("pay_0_delay_months")[TARGET].agg(n="size", rate="mean").reset_index()
    print("-- default rate by pay_0_delay_months --")
    print(p0.assign(rate_pct=(p0["rate"] * 100).round(1)).drop(columns=["rate"]).to_string(index=False))
    months = [("Apr 2005", "pay_6_delay_months"), ("May 2005", "pay_5_delay_months"),
              ("Jun 2005", "pay_4_delay_months"), ("Jul 2005", "pay_3_delay_months"),
              ("Aug 2005", "pay_2_delay_months"), ("Sep 2005", "pay_0_delay_months")]
    print("-- delay trend (avg delay months / % clients delayed) --")
    for label, col in months:
        print(f"  {label}: avg {cust[col].mean():.4f}, delayed {float((cust[col] >= 1).mean()) * 100:.2f}%")
    dec = pred.groupby("score_decile")["y_true"].agg(n="size", defaults="sum", rate="mean").reset_index()
    dec["lift"] = dec["rate"] / float(pred["y_true"].mean())
    dec["cumulative_capture_pct"] = dec["defaults"].cumsum() / 1991 * 100
    print("-- score deciles (1 = highest calibrated probability) --")
    print(dec.round(4).to_string(index=False))
    print("\nAll Power BI data checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
