# Credit Card Default Prediction

UCI "Default of Credit Card Clients" dataset (Taiwan credit card clients, April–September 2005, 30,000 rows). The goal is to predict whether a client will default next month. Target roles: Bank Data Analyst and Credit Risk Analyst. Project notes (repository-local summary of the plan, cleaning decisions, Power BI specification and interview talking points): `docs/project-notes.md`.

> Note: This is old data from Taiwan in 2005. It is suitable only as a portfolio demonstration. It does not represent the current Hong Kong market, and it is not a real credit model used by any bank.

## Dataset

- Dataset: Default of Credit Card Clients, UCI Machine Learning Repository
- Dataset page: https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients
- DOI: https://doi.org/10.24432/C55S3H
- Direct download (.zip): https://archive.ics.uci.edu/static/public/350/default+of+credit+card+clients.zip
- Raw file is included in this repo at `raw data/Default of Credit Card Clients.tsv` (uploaded 2026-11-26 via GitHub web, 2,867,294 bytes). **It is tab-separated ASCII text, not an Excel workbook** — it was uploaded with a `.xls` name, but that name is wrong and must not be used to describe it. Do not try to open it with an Excel reader (`calamine` / `xlrd` cannot read it). Load it with `pandas.read_csv(..., sep="\t", header=1)`; see `src/data_loading.py`. Content verified identical to the local genuine UCI `.xls` copy (30,000 rows, cell-for-cell match, 2026-11-26); the file-size difference is only due to Excel encoding. The UCI download links above remain the original source.
- The tracked file was renamed from `.xls` to `.tsv` to match its actual format; the old `.xls` name has been removed from the repository (the data itself was not deleted).
- Processed file `data/processed/credit_features.csv` is included in this repo (36 columns: the 34 columns from notebook 01 plus the two denominator flags `pay_ratio_1_denominator_le_0` and `pay_ratio_avg_denominator_le_0`; see `src/features.py`)

## Power BI report

Three-page report built in Power BI Service on the validated data layer in `powerbi/data/`:

- **Live report (public, no sign-in needed):** https://app.powerbi.com/view?r=eyJrIjoiNzExODZlNTgtODEyYy00Y2NkLWE4MTEtOTRlMTQ3YzhlMTMzIiwidCI6IjZjMWQ0MTUyLTM5ZDAtNDRjYS04OGQ5LWI4ZDZkZGNhMDcwOCIsImMiOjEwfQ%3D%3D
- **PDF export:** [`powerbi/Credit_Card_Default_Prediction.pdf`](powerbi/Credit_Card_Default_Prediction.pdf)
- **P1 Portfolio overview** — who defaults most, before any modelling (30,000 clients; lowest credit-limit quartile defaults at 31.8% vs 14.0% in the highest)
- **P2 Repayment behaviour and risk** — delay is the dominant signal (worst delay 3+ months: 62.9% default rate vs 11.7% with no delay)
- **P3 Model performance + threshold explorer** — champion vs four candidates, calibration, an interactive threshold explorer on calibrated probabilities, and the approved three-zone policy (Pass < 0.14 / Watchlist 0.14–0.50 / Flag ≥ 0.50)

Build specification with per-visual check numbers: `powerbi/report-spec.md`; DAX measures: `powerbi/measures.dax`. Every figure in the report reconciles to the CSVs in `powerbi/data/`, which CI regenerates and drift-checks on every push.

**How to read it (2 minutes):** start on P1 for the portfolio picture (who defaults most), move to P2 for the behavioural evidence behind the model (delay dominates), then P3 — drag the threshold slicer and watch recall, precision and total cost trade off; the three-zone chart shows why the Watchlist (0.14–0.50), holding 47.2% of all defaults, matters as much as the Flag zone.

![P1 — Portfolio overview](powerbi/screenshots/p1-portfolio-overview.png)

![P2 — Repayment behaviour and risk](powerbi/screenshots/p2-repayment-behaviour.png)

![P3 — Model performance + threshold explorer](powerbi/screenshots/p3-model-performance.png)

## File structure

```
credit-default-project/
├── data/
│   ├── raw/          # Local genuine UCI .xls only (ignored by git, not in the repo)
│   ├── interim/      # credit_raw.csv, generated from the TSV (ignored by git)
│   └── processed/    # credit_features.csv (output of notebook 01)
├── notebooks/
│   ├── 01_eda.ipynb                  # Exploratory analysis (runs clean)
│   ├── 02_baseline_logistic.ipynb   # Logistic regression baseline, 80/20 split (runs clean)
│   └── 03_tree_models.ipynb         # Tree models, selection, calibration, bootstrap (70/30 split; runs clean)
├── reports/
│   ├── model_results.csv             # Model results table (80/20 rows + labelled 70/30 rows incl. calibrated champion)
│   ├── model_predictions.csv         # Test-set risk scores per model + calibrated probability (from notebook 03)
│   ├── confusion_matrix.csv          # Per-model TN/FP/FN/TP at threshold 0.5 on raw risk score (from notebook 03)
│   ├── calibration_table.csv         # 10-decile calibration table for the champion (from notebook 03)
│   └── findings.md                   # Five number-backed findings (no causal claims)
├── sql/
│   ├── 01_create_raw.sql             # Load raw data into credit_raw
│   ├── 02_profile_checks.sql         # Read-only profiling checks
│   ├── 03_clean.sql                  # Build the cleaned table credit_clean
│   ├── 04_features.sql               # Build credit_features (38 columns; first 36 match pandas)
│   ├── 05_validation.sql             # 43 zero-tolerance checks incl. SQL/pandas reconciliation
│   ├── run_all.sql                   # Run 01 → 05 in order
│   └── README.md                     # How to run DuckDB and the cleaning decisions
├── src/
│   ├── data_loading.py               # Canonical TSV loader + raw schema assertions
│   ├── features.py                   # Shared feature generation + denominator flags
│   └── models.py                     # Shared pipelines, candidates, BalancedHistGB, metrics (notebook 03 + validator)
├── scripts/
│   ├── validate_sql.py               # Enforceable SQL 01-05 validation (exits non-zero on FAIL)
│   ├── smoke_test.py                 # Data, features, SQL 01-05 and model smoke test
│   ├── validate_models.py            # Recompute model metrics/calibration + synthetic stress test (exits non-zero on FAIL)
│   ├── check_output_drift.py         # Regenerated-vs-committed reports drift check (CI)
│   └── prepare_powerbi_data.py       # Build powerbi/data tables with reconciliation asserts (CI)
├── powerbi/
│   ├── data/                         # customers / predictions / model_results_long / threshold_table (generated)
│   ├── measures.dax                  # DAX measures incl. What-if threshold parameter
│   ├── report-spec.md                # Three-page report specification with check numbers
│   └── Credit_Card_Default_Prediction.pdf  # PDF export of the three-page report
├── docs/
│   └── project-notes.md              # Repository-local project notes
├── .github/workflows/smoke-test.yml  # CI: SQL validation + smoke test + all three notebooks
├── requirements.txt                  # Bounded dependencies (Python 3.12)
├── raw data/                         # Tracked TSV raw file — see Dataset section
└── README.md
```

## How to run

1. Install the requirements: `pip install -r requirements.txt` (Python 3.12; version ranges are bounded, not pinned to exact releases).
2. Validate the SQL layer: `python scripts/validate_sql.py` — runs the full pipeline 01 → 05 in a fresh DuckDB file and asserts all 43 checks in `05_validation.sql` pass (including the SQL/pandas reconciliation, 0 mismatches), exiting non-zero on any failure. The same validator runs in CI.
3. Run the notebooks in order: `01_eda.ipynb` → `02_baseline_logistic.ipynb` → `03_tree_models.ipynb` (Restart & Run All). No manual download is needed: a clean clone already contains the tracked TSV raw file, and the notebooks load it directly. Paths are resolved automatically to the project root. Order matters for the reports: notebook 02 regenerates `reports/model_results.csv` with the 80/20 rows, and notebook 03 then appends its labelled 70/30 rows and the calibrated-champion row (re-running notebook 03 replaces its own rows rather than duplicating them).
4. Validate the model outputs: `python scripts/validate_models.py` — recomputes every final-test metric, the confusion matrices and the calibration statistics from the exported CSVs, checks them against `reports/model_results.csv`, and runs a synthetic direction stress test (high-delay scenarios must score higher than no-delay scenarios). Exits non-zero on any failure; the same validator runs in CI, followed by an output-drift check (`scripts/check_output_drift.py`) that compares the regenerated reports against the committed ones.
5. Build the Power BI data layer: `python scripts/prepare_powerbi_data.py` — generates `powerbi/data/` (customers with EDA-consistent groupings, predictions with score deciles, long-format model results, and a 0.05–0.95 threshold table on the calibrated probability), asserting every total against its source CSV. Then follow `powerbi/report-spec.md` (data model, DAX measures in `powerbi/measures.dax`, per-visual check numbers) to build the three-page report.

## Environment / Platform

- **Reference environment:** GitHub Actions (ubuntu, Python 3.12). The committed outputs (notebook results, `reports/*.csv`) are generated with **scikit-learn 1.6.1**, the reference resolution of the `>=1.5,<1.7` range in `requirements.txt`; CI is the reference environment and regenerates everything on each push. Notebook 03 prints its library versions and asserts scikit-learn is in [1.5, 1.7) before generating anything, so a wrong-generation environment fails loudly instead of silently producing different numbers.
- **Reproduce locally:** create a Python 3.12 venv, run `pip install -r requirements.txt`, then `pip install scikit-learn==1.6.1`. (Reference generation used Python 3.12.3, scikit-learn 1.6.1, XGBoost 2.1.4, pandas 2.2.3, numpy 2.2.6, DuckDB 1.5.6.)
- **macOS note (XGBoost / libomp):** the XGBoost wheel needs the OpenMP runtime (`libomp`). If it is missing, install it yourself with `brew install libomp` — this project never installs system packages silently. To check your setup, run `python -c "import xgboost; print(xgboost.__version__)"`. The missing-libomp failure looks like an `OSError` about `libomp.dylib` not being loaded (or an XGBoostError mentioning OpenMP) at import time; after `brew install libomp`, re-run the check command in a fresh shell.

## Results (run on real data, not pre-filled)

- Overall default rate **22.12%** (6,636 / 30,000). Default is the minority class.
- The strongest signal is repayment delay: clients delayed by 2 months in the most recent month (PAY_0 = 2) had a default rate of **69.1%**, and those delayed by 3 months had a rate of **75.8%**; the worst delay of 7 months in six months reached 83.6%.
- The lowest credit-limit quartile had a default rate of 31.8%, compared with 14.0% in the highest quartile.
- Model selection is by 5-fold cross-validation inside the training data only; the selected model is then evaluated once on the final test set. `reports/model_results.csv` labels CV rows and the final-test row separately — do not compare them as if they were the same thing.
- Cross-validation (train only, 5-fold, threshold 0.5): baseline **AUC 0.7692, recall 0.3692, precision 0.6605, accuracy 0.8185**; `class_weight='balanced'` **AUC 0.7700, recall 0.6125, precision 0.4699, accuracy 0.7613**. Selection rule: higher CV AUC wins, with CV recall breaking a near-tie (gap < 0.001). The AUC gap here is 0.0008, inside the near-tie band, and the balanced version also has the higher recall (0.6125 vs 0.3692), so it is selected under both parts of the rule.
- Final test, selected model only (`class_weight='balanced'`, threshold 0.5, stratified 80/20 split, random_state=42): **AUC 0.7539, recall 0.5818, precision 0.4555, accuracy 0.7537**.
- Tree-model comparison (`03_tree_models.ipynb`, stratified **70/30** split — a different split, so these numbers are **not comparable** with the 80/20 figures above; the two logistic candidates were re-run on 70/30 for continuity). Five candidates were cross-validated on the 21,000-row training set only. Mean CV AUC: HistGradientBoosting **0.7849**, XGBoost **0.7807**, logistic (balanced) **0.7707**, logistic (baseline) **0.7696**, Random Forest **0.7686**. The champion is **HistGradientBoosting**, selected outright — its 0.0041 margin over XGBoost exceeds the 0.001 near-tie band, so the recall tie-break was not needed. Random Forest did not beat balanced logistic regression on CV AUC: bagging alone added no ranking power here, while sequential boosting did.
- Final test (70/30, threshold 0.5 on the raw risk score): champion HistGradientBoosting **AUC 0.7774, PR-AUC 0.5511, recall 0.6097, precision 0.4740, F1 0.5334, accuracy 0.7640, balanced accuracy 0.7088, specificity 0.8078, flag rate 0.2846** (confusion matrix TN 5,662 / FP 1,347 / FN 777 / TP 1,214); XGBoost (AUC 0.7753, PR-AUC 0.5542) and Random Forest (AUC 0.7622) are reported as comparison only. A paired bootstrap on the test set (B = 2,000) puts the HistGradientBoosting − XGBoost ΔAUC at +0.0021 with a 95% CI of [−0.0018, +0.0059] — the interval includes 0, so the champion's test-set advantage over XGBoost is uncertain; the champion stands on its CV selection, not on test performance. Permutation importance (test set) puts `max_delay_6m` (0.0507) and `pay_0_delay_months` (0.0224) first, with `utilisation_1` third (0.0130); the delay columns are collinear, so read them as a group (summed delay-group drop 0.0783).
- Risk scores are not probabilities until calibrated. The balanced models' raw scores rank clients but overstate frequency (champion mean raw score 0.4195 vs actual default rate 0.2212). Isotonic calibration of the champion (fitted on the training data only) produces the `calibrated_probability_hist_gradient_boosting` column: mean 0.2207, Brier score 0.1788 → **0.1351**, log loss 0.5413 → **0.4294**, with a reliability table in `reports/calibration_table.csv` (highest decile: predicted 0.7203 vs observed 0.7000). Thresholding the calibrated probability at 0.5 is a stricter operating point (recall 0.3581, precision 0.6701, flag rate 0.1182), reported separately from the raw-score cut — see `reports/findings.md` for the five findings, including the two individual examples (ID 4388: raw score 0.8749, calibrated probability 61.7%; ID 6782: 0.0947, 2.7%).
- Intentional change vs the previous test metrics (2026-11-25: balanced AUC 0.7486, recall 0.5848, precision 0.4491, accuracy 0.7495): AUC +0.0053, precision +0.0064, recall −0.0030, accuracy +0.0042. The change comes from the corrected methodology — the two denominator flags are now model features, the imputer is fitted on training data only, and one-hot encoding drops the reference category. The underlying data and split are unchanged (30,000 rows, 6,636 defaults, same 80/20 split).
- Coefficients are conditional associations relative to each variable's reference category (`OneHotEncoder(drop="first")`), not independent causal effects. Delay features are strongly correlated, so individual coefficients are unstable: `consecutive_delay` can carry a negative coefficient even though delay itself raises default risk, because `delay_months_cnt` and related fields already carry most of that signal. Do not describe a single coefficient as "changing this one thing by itself causes this change in default risk".

## Progress (four-week plan in `docs/project-notes.md`; updated at every stage push)

- [x] **Stage 1 — SQL data layer** (Week 1): `01_create_raw.sql` → `05_validation.sql` + `run_all.sql`; 43 zero-tolerance checks incl. SQL/pandas reconciliation, all enforced in CI
- [x] **Stage 2 — Tree models + model-review remediation** (Week 2): five candidates on a 70/30 split, champion HistGradientBoosting selected by CV AUC; isotonic calibration (Brier 0.1788 → 0.1351); paired-bootstrap ΔAUC CI reported; `scripts/validate_models.py` + CI drift check; outputs regenerated in the reference environment (scikit-learn 1.6.1)
- [x] **Stage 3 — Power BI report** (Week 3, pushed 2026-12-09): three-page report (P1 overview, P2 repayment behaviour, P3 model performance + threshold explorer with the three-zone policy Pass < 0.14 / Watchlist 0.14–0.50 / Flag ≥ 0.50); live link and PDF in the Power BI section above; CI regenerates `powerbi/data/` and drift-checks it on every push
- [x] **Stage 4 — Final polish** (Week 4, completed 2026-12-09): public report link live (publish-to-web, verified signed-out with a working threshold slicer), screenshots and reading guide added above; fresh-clone verification passed (SQL 43/43, model validation 33/33, Power BI data layer regenerates with zero drift)
