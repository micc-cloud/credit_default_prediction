# Power BI Report Specification — Credit Card Default Prediction

Three-page report (P1 overview, P2 repayment behaviour and risk, P3 model
performance + threshold explorer) built on the data layer in `powerbi/data/`
and the measures in `powerbi/measures.dax`. Every visual below lists its
type, fields/measures, sort order, title, and the exact numbers it must show
so the built report can be verified cell by cell.

**Status:** P3 design approved by the user on 2026-12-03 — champion
calibrated probability, threshold explorer defaulting to 0.5, and the
three-zone classification (Pass < 0.14 / Watchlist 0.14–0.50 / Flag ≥ 0.50;
see §1.3 and §4.1). The data layer carries both raw risk scores and the
calibrated probability, so P3 can show the raw-score operating point for
contrast without a data change. P1/P2 presentation corrections requested by
the user on 2026-12-04 (sparse-bin merging on P1.5, small-sample note on
P1.3, cohort note and explicit dual axes on P2.5, separated observation /
refresh dates in the footer) are incorporated in §1.4, §2, §3 and §5
item 10.

## 1. Data model

### 1.1 Refresh flow

1. Run `python scripts/prepare_powerbi_data.py` (regenerates `powerbi/data/`
   from `data/processed/credit_features.csv` and `reports/*.csv`; asserts all
   reconciliations, exits non-zero on any mismatch).
2. In Power BI: Get Data → Text/CSV for the four files in `powerbi/data/`
   (table names: `customers`, `predictions`, `model_results_long`,
   `threshold_table`).
3. Create the two calculated tables from `powerbi/measures.dax` (`Threshold`
   What-if parameter, `Month` dimension) and paste in the measures.
4. Set the relationship and sort-by columns below, then build the pages.

### 1.2 Tables and relationships

| Table | Rows | Grain | Key columns |
| --- | ---: | --- | --- |
| `customers` | 30,000 | one row per client (full dataset) | `ID`, `LIMIT_BAL`, `SEX`, `education_label`, `marriage_label`, `AGE`, `BILL_AMT1..6`, `PAY_AMT1..6`, `pay_*_delay_months`, `utilisation_1`, `pay_ratio_1`, `pay_ratio_avg`, `max_delay_6m`, `delay_months_cnt`, `consecutive_delay`, `bill_trend`, `default_payment_next_month`, grouping columns + `*_sort` companions |
| `predictions` | 9,000 | one row per test-set client | `ID`, `y_true`, `y_pred_*` / `risk_score_*` (5 models), `calibrated_probability_hist_gradient_boosting`, `score_decile`, `score_decile_label`, `risk_zone`, `risk_zone_sort` |
| `model_results_long` | 88 | one row per Model × Split × Metric | `Model`, `Split`, `Metric`, `Value` |
| `threshold_table` | 91 | one row per threshold 0.05–0.95 | `threshold`, `TP`, `FP`, `FN`, `TN`, `recall`, `precision`, `f1`, `flag_rate`, `cost_fn_fp_5to1`, `cost_fn_fp_10to1`, marker flags |
| `Threshold` (calculated) | 91 | What-if parameter | `Threshold` |
| `Month` (calculated) | 6 | trend axis Apr–Sep 2005 | `MonthOffset`, `MonthLabel`, `MonthSort` |

- **Relationship:** `predictions[ID]` (many) → `customers[ID]` (one),
  cross-filter direction **Both** (needed so the P3 high-risk table can show
  customer attributes for flagged test clients).
- `model_results_long`, `threshold_table`, `Threshold` and `Month` stay
  disconnected (no relationships).
- **Sort-by columns** (Column tools → Sort by column): `limit_quartile` by
  `limit_quartile_sort`; `utilisation_band` by `utilisation_band_sort`;
  `age_band` by `age_band_sort`; `max_delay_group` by
  `max_delay_group_sort`; `pay_ratio_band` by `pay_ratio_band_sort`;
  `score_decile_label` by `score_decile`; `risk_zone` by `risk_zone_sort`;
  `Month[MonthLabel]` by
  `Month[MonthSort]`.
- **Formats:** rate/recall/precision/F1/flag measures → Percentage, 1 decimal
  (2 where stated); `Avg Credit Limit` → whole number, thousands separator,
  currency label TWD in titles; `Lift` → 2 decimals; probabilities → 1
  decimal percent in tables, 4 decimals in tooltips if shown raw.

### 1.3 Grouping definitions (from `scripts/prepare_powerbi_data.py`)

- `limit_quartile`: `pd.qcut(LIMIT_BAL, 4)` — Q1 ≤ 50,000; Q2 50,000–140,000;
  Q3 140,000–240,000; Q4 > 240,000 TWD (notebook 01 §4).
- `utilisation_band`: `pd.qcut(utilisation_1, 4)` — Q1 ≤ 0.022; Q2
  0.022–0.314; Q3 0.314–0.830; Q4 > 0.830 (notebook 01 §8).
- `age_band`: 5-year bands 20–24 … 50–54, 55+ (notebook 01 histogram bins,
  sparse tail collapsed).
- `max_delay_group`: `max_delay_6m` as 0 / 1 / 2 / 3+.
- `pay_ratio_band`: `pay_ratio_avg` as Missing (no positive bill) / 0% /
  1–10% / 11–50% / 51–100% / Over 100% repaid.
- `score_decile`: 1 = highest calibrated probability … 10 = lowest, equal
  counts of 900, same ranking as notebook 03's calibration table (decile 1 =
  calibration bin 10).
- `risk_zone` (approved 2026-12-03): **Pass** calibrated probability < 0.14
  (4,070 clients, 45.2%); **Watchlist** 0.14–0.50 (3,866, 43.0%); **Flag**
  ≥ 0.50 (1,064, 11.8%). The 0.14 boundary is the 5:1 cost-optimal threshold
  (theory 1/(1+5) ≈ 0.167, empirical 0.14); 0.50 is the default action line.
  Watchlist means enhanced monitoring / limit review, not case-by-case
  manual approval.

### 1.4 Global

- Page size 16:9. One accent colour for bars (e.g. #3B6EA5, matching the
  notebook charts), grey for reference lines.
- Every page footer (small grey text): "Data: UCI Default of Credit Card
  Clients (Taiwan). Observation period: Apr–Sep 2005 (30,000 clients).
  Report refreshed: Dec 2026. Portfolio demonstration on historical data;
  not a production credit model." (Observation period and refresh date are
  stated separately so the 2005 data window is never confused with the
  report's build date — user correction, 2026-12-04.)
- Data labels ON for all bar/column visuals (1-decimal %).

## 2. P1 — Portfolio overview

Question the page answers: *which clients default most, before any modelling?*

| # | Visual | Type | Fields / measures | Sort | Title | Must show (check) |
| --- | --- | --- | --- | --- | --- | --- |
| P1.1 | KPI cards (×4) | Card | `Total Customers`; `Default Rate`; `Avg Credit Limit`; `Avg Age` | — | "Total customers" / "Default rate" / "Average credit limit (TWD)" / "Average age" | **30,000**; **22.12%**; **167,484**; **35.5** |
| P1.2 | Default rate by credit-limit quartile | Clustered column | X `limit_quartile`, Y `Default Rate`; tooltip `Total Customers` | `limit_quartile_sort` asc | "Default rate by credit limit quartile" | Q1 **31.8%** (n 7,676), Q2 **24.7%** (7,614), Q3 **17.3%** (7,643), Q4 **14.0%** (7,067) |
| P1.3 | Default rate by education | Bar | Y `education_label`, X `Default Rate`; tooltip `Total Customers` (sample size must be visible for every bar) | `Default Rate` desc | "Default rate by education" | High school **25.2%** (4,917), University **23.7%** (14,030), Graduate school **19.2%** (10,585), Others / Unknown **7.1%** (468 — small n, keep visible, do not hide). Note under chart: "Others / Unknown has only 468 clients — interpret its rate with caution." (user correction, 2026-12-04) |
| P1.4 | Default rate by age band | Clustered column | X `age_band`, Y `Default Rate`; tooltip `Total Customers` | `age_band_sort` asc | "Default rate by age band" | 20–24 **27.2%**, 25–29 **21.2%**, 30–34 **19.3%**, 35–39 **21.4%**, 40–44 **22.5%**, 45–49 **23.6%**, 50–54 **24.4%**, 55+ **26.7%** (youngest and oldest bands highest; age is a weak signal overall) |
| P1.5 | Credit-limit distribution | Column (binned) + line | X `LIMIT_BAL` binned: 50,000-wide bins from 0 to 500,000, then one combined top bin "500k+" (`LIMIT_BAL` > 500,000); Y `Total Customers`; secondary line `Default Rate` | bin asc ("500k+" last) | "Clients and default rate by credit limit (TWD 50k bins)" | Bin n / default rate: 0–50k **7,676 / 31.8%**; 50–100k **4,822 / 25.8%**; 100–150k **3,902 / 21.1%**; 150–200k **3,978 / 17.8%**; 200–250k **2,905 / 16.5%**; 250–300k **2,154 / 15.4%**; 300–350k **1,206 / 13.0%**; 350–400k **1,553 / 14.9%**; 400–450k **573 / 13.6%**; 450–500k **1,025 / 11.3%**; 500k+ **206 / 11.2%**. No bin below n = 30. Note under chart: "Bins above TWD 500k are combined (n = 206) to avoid sparse-bin rates." (Uncapped 50k bins above 500k held as few as 1–5 clients with meaningless 0% rates — user correction, 2026-12-04.) Counts concentrated at low limits; default-rate line falls as limit rises (consistent with P1.2) |
| P1.6 | Insight box | Text box | — | — | "What this page says" | Text: "Lower-limit clients default far more often (31.8% in the lowest quartile vs 14.0% in the highest). Education and age separate risk only modestly — repayment behaviour (P2) is where the strong signal lives." |

## 3. P2 — Repayment behaviour and risk

Question the page answers: *how strongly does repayment behaviour separate
defaulters from non-defaulters?*

| # | Visual | Type | Fields / measures | Sort | Title | Must show (check) |
| --- | --- | --- | --- | --- | --- | --- |
| P2.1 | Default rate by worst delay | Clustered column | X `max_delay_group`, Y `Default Rate`; tooltip `Total Customers` | `max_delay_group_sort` asc | "Default rate by worst delay in 6 months" | 0 → **11.7%** (19,931), 1 → **25.0%** (1,689), 2 → **43.6%** (7,187), 3+ → **62.9%** (1,193) |
| P2.2 | Default rate by most-recent delay | Clustered column | X `pay_0_delay_months` grouped 0 / 1 / 2 / 3 / 4+ (Power BI grouping), Y `Default Rate`; tooltip `Total Customers` | group asc | "Default rate by most recent delay (Sep 2005)" | 0 → **13.8%** (23,182; merges no-consumption / paid-duly / revolving), 1 → **33.9%** (3,688), 2 → **69.1%** (2,667), 3 → **75.8%** (322), 4+ → **63.1%** (141, small n) |
| P2.3 | Default rate by utilisation band | Clustered column | X `utilisation_band`, Y `Default Rate`; tooltip `Total Customers` | `utilisation_band_sort` asc | "Default rate by credit utilisation (most recent month)" | Q1 **21.0%**, Q2 **15.8%**, Q3 **25.1%**, Q4 **26.5%** (7,500 each). **Non-monotone:** Q1 (includes zero/negative bills) sits above Q2 — the insight box must say so; do not draw a trend line implying monotonicity |
| P2.4 | Default rate by repayment-ratio band | Clustered column | X `pay_ratio_band`, Y `Default Rate`; tooltip `Total Customers` | `pay_ratio_band_sort` asc | "Default rate by 6-month repayment ratio" | Missing **34.4%** (1,071), 0% **39.4%** (563), 1–10% **26.5%** (14,159), 11–50% **17.6%** (5,943), 51–100% **15.5%** (5,338), Over 100% **14.6%** (2,926) |
| P2.5 | Delay trend Apr–Sep 2005 | Line (2 series, dual axis) | X `Month[MonthLabel]`, primary Y `Pct Clients Delayed` (axis title "% of clients delayed", series colour #3B6EA5 blue), secondary Y `Avg Delay Months` (axis title "Average delay (months)", series colour #E67E22 orange); legend names match the axis titles; data labels on both series | `MonthSort` asc | "Repayment delay trend, Apr–Sep 2005" | % delayed: Apr **10.26%**, May **9.89%**, Jun **11.70%**, Jul **14.04%**, Aug **14.79%**, Sep **22.73%**; avg delay months 0.2266 → 0.3568. The two series use different units — axis titles and colours must make that unmistakable so their absolute heights are never compared. Note under chart: "Same 30,000-client cohort tracked Apr–Sep 2005. Descriptive only — not evidence of market-wide deterioration or causation." (user corrections, 2026-12-04) |
| P2.6 | Insight box | Text box | — | — | "What this page says" | Text: "Delay is the dominant signal: clients already 2+ months behind default at 43.6–62.9%, versus 11.7% for clients with no delay. Utilisation adds signal but is not monotone — the lowest-utilisation quartile still defaults at 21.0%. These are associations in 2005 data, not causal effects." |

## 4. P3 — Model performance + threshold explorer

Question the page answers: *how well does the champion rank and calibrate,
and what does each threshold choice cost?* Threshold-driven visuals
(P3.4–P3.6) read the `Threshold` What-if slicer (0.05–0.95, step 0.01,
default 0.5) through the measures in `powerbi/measures.dax`. The three-zone
visual (P3.7) and the Flag-zone table (P3.9) use the fixed approved zones
and do not move with the slicer.

| # | Visual | Type | Fields / measures | Sort | Title | Must show (check) |
| --- | --- | --- | --- | --- | --- | --- |
| P3.1 | Model comparison | Matrix | Rows `model_results_long[Model]`, Columns `model_results_long[Metric]`, Values `Metric Value`; page/visual filter `Split` contains "70/30"; show metrics AUC, PR-AUC, Recall (default), Precision (default), F1 for the five final-test rows, plus a CV AUC column from the CV rows (use two matrices side by side: "CV (train only)" and "Final test", or one matrix with `Split` on columns) | Model order: HistGradientBoosting, XGBoost, Random Forest, Logistic balanced, Logistic baseline (custom sort or sort by CV AUC desc) | "Model comparison — 70/30 split (champion selected by CV AUC)" | CV AUC: HistGB **0.7849**, XGB **0.7807**, LogBal **0.7707**, LogBase **0.7696**, RF **0.7686**. Test AUC / PR-AUC / Recall / Precision / F1: HistGB **0.7774 / 0.5511 / 0.6097 / 0.4740 / 0.5334**; XGB **0.7753 / 0.5542 / 0.6123 / 0.4710 / 0.5324**; RF **0.7622 / 0.5335 / 0.3511 / 0.6442 / 0.4545**; LogBal **0.7612 / 0.5236 / 0.5907 / 0.4572 / 0.5155**; LogBase **0.7593 / 0.5236 / 0.3561 / 0.6505 / 0.4602**. Footnote under matrix: "Test metrics at threshold 0.5 on raw risk scores. HistGB−XGB ΔAUC +0.0021, 95% CI [−0.0018, +0.0059] (paired bootstrap) — includes 0; champion stands on CV selection." |
| P3.2 | Calibration KPIs | Cards (×4) | `Avg Calibrated Probability`; static cards from calibrated row: Brier, Log loss; `Test Default Rate` | — | "Calibrated champion — frequency accuracy" | Avg calibrated probability **22.07%** vs test prevalence **22.12%**; Brier **0.1351** (raw score 0.1788); log loss **0.4294** (raw 0.5413) |
| P3.3 | Calibrated probability distribution | Clustered column | X `calibrated_probability_hist_gradient_boosting` binned (bin size 0.05), Y count of `predictions`, Legend `y_true` (0 = repaid, 1 = defaulted; rename via legend labels) | bin asc | "Calibrated probability distribution by actual outcome (test set)" | Mass concentrated below 0.3; defaulted share rises with probability; total bars sum to 9,000 (1,991 defaulted / 7,009 repaid) |
| P3.4 | Threshold slicer + KPI cards | Slicer + Cards (×8) | Slicer `Threshold[Threshold]` (single select, default 0.5); Cards: `Recall`, `Precision`, `F1 Score`, `Flag Rate`, `TP`, `FP`, `FN`, `TN` (+ `Total Cost 5to1`, `Total Cost 10to1` as small cards) | — | "Threshold explorer — champion calibrated probability" | At **0.50**: Recall **35.81%**, Precision **67.01%**, F1 **46.68%**, Flag Rate **11.82%**, TP **713** / FP **351** / FN **1,278** / TN **6,658**, cost 5:1 **6,741**, cost 10:1 **13,131**. Moving the slicer must update every card |
| P3.5 | Confusion matrix | Matrix (2×2) or 4 cards in a grid | Cells from `TP`/`FP`/`FN`/`TN` measures; row labels Actual default / Actual repaid; column labels Flagged / Not flagged | — | "Confusion matrix at current threshold" | At 0.50: [[TN 6,658, FP 351], [FN 1,278, TP 713]]. Annotation beside it: "Raw risk score at 0.5 (for contrast): TP 1,214 / FP 1,347 / FN 777 / TN 5,662 — the calibrated 0.5 cut is far stricter because calibrated probabilities are frequencies, not inflated scores." |
| P3.6 | Threshold trade-off curves | Line chart | X `threshold_table[threshold]`, Y `recall`, `precision`, `f1` (three series); markers via constant lines / annotations: zone boundaries **0.14** and **0.50** (primary), F1-max **0.25** and 10:1 cost point **0.09** (reference) | threshold asc | "Recall / precision / F1 by threshold (calibrated probability)" | F1 peaks at **0.25** (F1 **0.5437**, recall 58.31%, precision 50.92%, flag 25.33%); cost-optimal 5:1 at **0.14** (recall 83.02%, precision 33.53%, flag 54.78%, cost 4,967); cost-optimal 10:1 at **0.09** (recall 93.07%, precision 27.73%, flag 74.24%, cost 6,209); default 0.50 marked. Note under chart: "Lower thresholds catch more defaults but flag most of the portfolio — the operating point is a business cost decision. For calibrated probabilities the cost-optimal threshold tracks 1/(1+r): r=1 → 0.50 (empirical 0.55), r=5 → 0.167 (empirical 0.14), r=10 → 0.091 (empirical 0.09)." |
| P3.7 | Three-zone summary | Column + line (combo) | X `risk_zone`, Y (columns) `Test Customers`, Y (line) `Test Default Rate`; data labels `Share of Defaults` + `Test Defaults` in tooltip | `risk_zone_sort` asc (Pass → Watchlist → Flag) | "Risk zones: clients, default rate and share of defaults" | **Pass** (< 0.14): **4,070 clients (45.2%)**, default rate **8.3%**, 338 defaults (**17.0%** of all defaults). **Watchlist** (0.14–0.50): **3,866 (43.0%)**, **24.3%**, 940 defaults (**47.2%**). **Flag** (≥ 0.50): **1,064 (11.8%)**, **67.0%**, 713 defaults (**35.8%**). Zone defaults sum to 1,991. Colour zones green / amber / red. Note under chart: "Watchlist = enhanced monitoring and limit review, not case-by-case manual approval. The Watchlist holds the largest share of defaults (47.2%) — most future defaults sit in the middle, not only in the Flag zone." |
| P3.8 | Decile lift | Column + line (combo) | X `score_decile_label`, Y (columns) `Test Default Rate`, Y (line) `Lift`; tooltip `Cumulative Default Capture`, `Test Customers` | `score_decile` asc (D1 first) | "Default rate and lift by calibrated-probability decile (D1 = riskiest 10%)" | D1 **70.00%** lift **3.16** capture **31.64%**; D2 **43.11%** / 1.95 / **51.13%**; D3 **25.67%** / 1.16 / 62.73%; D4 **15.33%** / 0.69 / 69.66%; D5 **21.33%** / 0.96 / 79.31%; D6 **15.22%** / 0.69 / 86.19%; D7 **10.89%** / 0.49 / 91.11%; D8 **8.22%** / 0.37 / 94.83%; D9 **7.67%** / 0.35 / 98.29%; D10 **3.78%** / 0.17 / 100%. **D4/D5 inversion is real** (middle-decile sampling noise) — do not smooth it away; footnote it |
| P3.9 | Flag-zone client table + Watchlist summary | Table + Cards | Table columns: `predictions[ID]`, `calibrated_probability_hist_gradient_boosting` (as %), `y_true` (rename "Actual default (1=yes)"), `risk_score_hist_gradient_boosting`, `customers[LIMIT_BAL]`, `customers[max_delay_6m]`, `customers[utilisation_1]`; visual-level filter `risk_zone` = "Flag" (the approved zone, fixed at ≥ 0.50 — independent of the explorer slicer). Watchlist summary cards (filter `risk_zone` = "Watchlist"): `Test Customers`, `Test Defaults`, `Test Default Rate`, `Share of Defaults`, `Avg Calibrated Probability` | Table: calibrated probability desc | "Flag-zone clients (calibrated probability ≥ 0.50, highest risk first)" / "Watchlist summary (0.14–0.50)" | Table: **1,064 rows**; top row ID **14440** (91.35%, actually defaulted); ID **4388** present at 61.65% (rank 862, defaulted); ID **6782** absent (2.70%, Pass zone). Watchlist cards: **3,866 clients**, **940 defaults**, default rate **24.3%**, **47.2%** of all defaults, avg calibrated probability **23.50%**; highest-probability Watchlist client ID **10317** (49.86%, defaulted — just below the Flag line; a good illustration that the boundary is an action line, not a safety line). Positioning note under the cards: "Watchlist clients receive enhanced monitoring and limit review; they are not individually manually approved." |
| P3.10 | Insight box | Text box | — | — | "What this page says" | Text: "The champion ranks well (test AUC 0.7774) and, after calibration, its probabilities match observed frequencies (Brier 0.1351). The riskiest decile defaults at 70.0% — 3.16× the base rate — and the top two deciles hold 51.1% of all defaults. In zone terms: the Flag zone (≥ 0.50) is small and dangerous (11.8% of clients, 67.0% defaulted), but the Watchlist (0.14–0.50) holds the largest share of defaults (47.2%) — monitoring the middle matters as much as acting on the top. Where to set the flagging threshold depends on the cost of a missed default versus a false alarm: F1 peaks at 0.25, a 5:1 cost ratio favours 0.14, 10:1 favours 0.09." |

### 4.1 Reading the threshold (footnote text for P3, place under P3.6)

> A threshold is an action line, not a safety line. Because the probabilities
> are calibrated, a client at 0.49 has roughly a 49% chance of defaulting —
> test clients scoring 0.45–0.55 defaulted at 45.5% (n = 277). Sitting just
> below the line does not make a client safe. The approved three-zone policy:
> **Pass** < 0.14 (4,070 clients, 45.2% of the test set, 8.3% defaulted —
> standard monitoring), **Watchlist** 0.14–0.50 (3,866 clients, 43.0%, 24.3%
> defaulted, holding 47.2% of all defaults — enhanced monitoring and limit
> review, not case-by-case manual approval), **Flag** ≥ 0.50 (1,064 clients,
> 11.8%, 67.0% defaulted — act). The 0.14 boundary is the 5:1 cost-optimal
> threshold (theory 1/(1+5) ≈ 0.167, empirical 0.14); cost-optimal thresholds
> for calibrated probabilities track 1/(1+r): r = 1 → 0.50 (empirical 0.55),
> r = 5 → 0.167 (empirical 0.14), r = 10 → 0.091 (empirical 0.09).
>
> Why the Flag zone catches "only" 35.8% of defaulters: at the calibrated
> 0.50 line, recall is 35.8% with precision 67.0%. The raw risk score at its
> own 0.5 line catches 61.0% of defaulters — but at 46.8% precision, flagging
> 28.8% of all clients. Same model, same ranking; the calibrated line is
> simply stricter because calibrated probabilities are true frequencies,
> while raw balanced scores are inflated (mean 0.42 vs actual 0.22). The
> model has not got worse — the 0.5 line means something different on each
> scale, which is exactly why the zones are set on the calibrated scale.

## 5. Verification checklist (after building)

1. P1.1 cards read 30,000 / 22.12% / 167,484 / 35.5.
2. P1.2 bars read 31.8 / 24.7 / 17.3 / 14.0 in Q1→Q4 order.
3. P2.1 bars read 11.7 / 25.0 / 43.6 / 62.9; P2.5 Sep point reads 22.73%.
4. P3.1 champion row reads CV AUC 0.7849, test AUC 0.7774 (70/30 filter on —
   if 0.7539 appears, the 80/20 rows are leaking into the visual).
5. Threshold slicer at 0.50: P3.4/P3.5 read TP 713 / FP 351 / FN 1,278 /
   TN 6,658; move slicer to 0.25 → F1 card reads 54.37%; to 0.14 → cost
   5:1 card reads 4,967 (its minimum); to 0.55 → Total Cost 1to1 reads
   1,628 (its minimum; 0.50 reads 1,629 — the 1:1 optimum is essentially
   flat around 0.50–0.55, as the 1/(1+r) theory predicts).
6. P3.8 D1 bar reads 70.00%, lift 3.16; D1+D2 cumulative capture 51.13%.
7. P3.7 zones read Pass 4,070 / 8.3% / 17.0%, Watchlist 3,866 / 24.3% /
   47.2%, Flag 1,064 / 67.0% / 35.8% (clients / default rate / share of
   defaults); zone defaults 338 + 940 + 713 = 1,991.
8. P3.9 Flag table shows 1,064 rows, ID 14440 first, ID 4388 present,
   ID 6782 absent; Watchlist cards read 3,866 / 940 / 24.3% / 47.2% /
   23.50%. The Flag table does NOT move with the explorer slicer (fixed
   zone); P3.4/P3.5 cards do.
9. Cross-check any figure against `powerbi/data/*.csv` and
   `reports/model_results.csv` — the CSVs are the source of truth; if the
   report disagrees, the report is wrong.
10. User corrections (2026-12-04): P1.5 shows 11 bins ending in "500k+"
    (n = 206, 11.2%) with the combined-bin note, and no bin below n = 30;
    P1.3 tooltip for Others / Unknown shows n = 468 and the caution note
    is present; P2.5 axis titles read "% of clients delayed" (blue) and
    "Average delay (months)" (orange) with the cohort/descriptive note
    under the chart; every page footer separates "Observation period:
    Apr–Sep 2005" from "Report refreshed: Dec 2026".
