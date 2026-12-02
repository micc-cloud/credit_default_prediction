# Findings — Credit Card Default Prediction

Five findings from the exploratory analysis (`notebooks/01_eda.ipynb`) and the
model comparison (`notebooks/03_tree_models.ipynb`). Every finding is tied to a
specific number produced by those notebooks. All statements describe
**associations in this dataset** (30,000 Taiwan credit card clients,
April–September 2005; overall default rate 22.12%). None of them claims that
changing a feature would change a client's outcome.

Model numbers below are from the **70/30 split** in notebook 03 (training
21,000 rows, test 9,000 rows, stratified, `random_state=42`). They are not
comparable with notebook 02's 80/20 numbers; `reports/model_results.csv` keeps
both generations, labelled by split.

## Finding 1 — Repayment delay is the dominant risk signal

Clients who were already delaying repayment defaulted at far higher rates than
clients who were not, and the gradient is steep.

- Default rate by most recent repayment status (`PAY_0`, notebook 01):
  on time / revolving (0) **12.8%**, 1 month delay **33.9%**, 2 months
  **69.1%**, 3 months **75.8%**.
- Default rate by worst delay in six months (`max_delay_6m`, notebook 01):
  0 months **11.7%**, 2 months **43.6%**, 3 months **62.2%**, 7 months
  **83.6%**.
- The champion model relies on the same signal (notebook 03, permutation
  importance on the test set): `max_delay_6m` **0.0507** and
  `pay_0_delay_months` **0.0224** are the two most important inputs; the nine
  delay-group features together account for **0.0783** of summed mean AUC
  drop. Because the delay columns are collinear, individual importances
  understate the group's combined contribution — read them as a group.

## Finding 2 — Boosting ranked clients better than bagging and logistic regression

With fixed, pre-registered hyperparameters and identical preprocessing, the
two boosting models separated defaulters from non-defaulters more accurately
than Random Forest or logistic regression.

- Mean CV AUC on the training set (notebook 03): HistGradientBoosting
  **0.7849**, XGBoost **0.7807**, logistic (balanced) **0.7707**, logistic
  (baseline) **0.7696**, Random Forest **0.7686**. The champion
  (HistGradientBoosting) won outright — its margin over XGBoost (0.0041)
  exceeded the 0.001 near-tie band, so the recall tie-break was not needed.
- Test AUC tells the same story: HistGradientBoosting **0.7774**, XGBoost
  **0.7753**, Random Forest **0.7622**, logistic (balanced) **0.7612**.
  Test PR-AUC (average precision, more sensitive to the minority class):
  XGBoost **0.5542**, HistGradientBoosting **0.5511**, Random Forest
  **0.5335**, logistic (balanced) **0.5236**.
- Random Forest did **not** beat balanced logistic regression on CV AUC
  (0.7686 vs 0.7707): bagging alone added no ranking power here, while
  sequential boosting did. This is a statement about this comparison with
  these settings, not a general ranking of algorithms.
- Uncertainty check (paired bootstrap on the test set, B = 2,000): the
  HistGradientBoosting − XGBoost ΔAUC is **+0.0021** with a 95% CI of
  **[−0.0018, +0.0059]** — the interval includes 0, so on test evidence
  alone the champion's advantage over XGBoost is uncertain. The champion
  stands because it was selected by cross-validation on the training
  data, not by test performance; the honest interview line is "CV picked
  HistGradientBoosting; on the test set it and XGBoost are statistically
  hard to separate."

## Finding 3 — Balancing trades precision for recall; the threshold is a policy choice

Every balanced model catches more defaults and raises more false alarms. The
trade-off is large, consistent, and driven by the decision threshold and class
weighting — not by ranking quality (AUC barely moves).

- Logistic baseline vs balanced on the test set (notebook 03): recall
  **0.3561 → 0.5907**, precision **0.6505 → 0.4572**, AUC **0.7593 → 0.7612**.
- Champion (HistGradientBoosting) at threshold 0.5 on its raw risk score:
  recall **0.6097**, precision **0.4740**, F1 **0.5334**, balanced accuracy
  **0.7088**, specificity **0.8078**, flag rate **0.2846**. Of 1,991 actual
  defaults it catches 1,214 and misses **777 (39.0%)**; of the 2,561 clients
  it flags, **1,347 (52.6%)** did not default.
- Random Forest's 0.5 cut is far more conservative: precision **0.6442**
  but recall only **0.3511**, flag rate **0.1206** — it flags fewer than
  half as many clients as the champion (1,085 vs 2,561) while ranking only
  slightly worse (AUC 0.7622 vs 0.7774). The gap between the two models at
  this threshold is mostly an operating-point difference, not a ranking
  difference.

Where to sit on this trade-off depends on the cost of a missed default versus
a false alarm — a business decision. The model supplies the ranking (risk
scores, and calibrated probabilities for the champion); threshold 0.5 in this
project is a reporting convention, not a recommendation.

## Finding 4 — Utilisation and credit limit add signal; demographics add little

Beyond delay behaviour, how much of the credit limit a client uses — and the
limit itself — separates risk, but the utilisation relationship is not
monotone, and demographic fields contribute almost nothing once behaviour is
known.

- Default rate by credit-limit quartile (notebook 01): lowest quartile
  **31.8%**, highest **14.0%**.
- Default rate by utilisation quartile (notebook 01): **21.0%**, **15.8%**,
  **25.1%**, **26.5%**. The highest-utilisation quartile defaults most, but
  the lowest quartile (which includes zero and negative bills) is also
  elevated — "lower utilisation is always safer" would be a misreading.
- Permutation importance (notebook 03): `utilisation_1` **0.0130** (3rd),
  `LIMIT_BAL` **0.0042**, `BILL_AMT1` **0.0023**; by contrast `SEX` **0.0001**,
  `AGE` **0.0002**, `education_label` **0.0009**, `marriage_label` **0.0005**.
  Recent payment amounts (`PAY_AMT2` 0.0043, `PAY_AMT3` 0.0032, `PAY_AMT1`
  0.0019) carry more weight than any demographic field.

## Finding 5 — A risk score ranks; only the calibrated probability estimates frequency

Two out-of-sample clients show what the model output looks like for one person
(notebook 03, sections 6–7; both clients are in the test set). Each client
gets two numbers: the champion's **raw risk score**, which only ranks, and
its **calibrated probability** (isotonic calibration fitted on the training
data only), which estimates how often similar clients defaulted.

- **ID 4388** (actual: defaulted) — six consecutive delayed months, worst
  delay 8 months, utilisation 1.252 (bill above the limit), six-month
  repayment ratio 0.000. Raw risk score **0.8749**; calibrated probability
  **61.7%** → flagged at either 0.5 cut, correct. (70/30 logistic balanced
  raw risk score: 0.9981, also flagged.)
- **ID 6782** (actual: did not default) — no delays, utilisation 0.165,
  six-month repayment ratio 0.745. Raw risk score **0.0947**; calibrated
  probability **2.7%** → not flagged, correct. (70/30 logistic balanced
  raw risk score: 0.0781, also not flagged.)

The two numbers must not be confused. Because the champion is
class-balanced, its raw scores run high: across the test set the mean raw
score is **0.4195** against an actual default rate of 0.2212, so reading a
raw score as a percentage would overstate risk roughly twofold. Calibration
fixes the scale without changing the ranking's substance: mean calibrated
probability **0.2207** (prevalence 0.2212), Brier score **0.1788 → 0.1351**,
log loss **0.5413 → 0.4294**, and the reliability table tracks the diagonal
closely (lowest decile: predicted 0.0425 vs observed 0.0378; highest
decile: 0.7203 vs 0.7000). Thresholding the calibrated probability at 0.5 is
a different, stricter operating point than thresholding the raw score —
recall **0.3581**, precision **0.6701**, flag rate **0.1182** — reported
separately in notebook 03, not as a better or worse model.

But two correct examples prove nothing about the model: across the full test
set the champion still misses 39.0% of defaults and flags 1,347 clients who
repay (Finding 3). The examples demonstrate how a score and a probability
are produced and read; the CV, test and calibration metrics are the evidence
for how well the model works.

## What these findings do not say

- **No causation.** Delay, utilisation and limits are associated with default
  in this data. Nothing here shows that changing a client's limit, bill or
  payment behaviour would change their default probability.
- **No present-day Hong Kong claim.** The data describe Taiwan cardholders in
  2005. Products, underwriting and macro conditions differ; the project
  demonstrates method on a public benchmark.
- **No deployment claim.** Hyperparameters were fixed in advance, the
  threshold is a convention, and the champion's error rates (Finding 3) are
  material. This is a validated modelling comparison, not a credit decision
  engine.

## Reproducibility

- Data and features: `notebooks/01_eda.ipynb`, `src/features.py`,
  `data/processed/credit_features.csv` (30,000 rows, 36 columns).
- Models and protocol: `notebooks/03_tree_models.ipynb` (70/30 split,
  `random_state=42`; champion selected by 5-fold CV AUC on training data only,
  recall tie-break within 0.001). Shared model definitions live in
  `src/models.py`; `scripts/validate_models.py` recomputes every reported
  metric from the exported files and runs a synthetic direction stress test.
- Numbers: `reports/model_results.csv` (80/20 and 70/30 generations,
  labelled; the calibrated champion is its own row), `reports/model_predictions.csv`
  (`risk_score_*` per model plus `calibrated_probability_hist_gradient_boosting`),
  `reports/confusion_matrix.csv`, `reports/calibration_table.csv`.
- Environment: committed outputs are generated in the reference environment
  (GitHub Actions, Python 3.12, scikit-learn 1.6.1); CI regenerates all
  notebooks and fails on output drift beyond tolerance
  (`scripts/check_output_drift.py`).
