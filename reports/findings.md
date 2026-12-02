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
  importance on the test set): `max_delay_6m` **0.0453** and
  `pay_0_delay_months` **0.0239** are the two most important inputs; the nine
  delay-group features together account for **0.0741** of summed mean AUC
  drop. Because the delay columns are collinear, individual importances
  understate the group's combined contribution — read them as a group.

## Finding 2 — Boosting ranked clients better than bagging and logistic regression

With fixed, pre-registered hyperparameters and identical preprocessing, the
two boosting models separated defaulters from non-defaulters more accurately
than Random Forest or logistic regression.

- Mean CV AUC on the training set (notebook 03): HistGradientBoosting
  **0.7850**, XGBoost **0.7807**, logistic (balanced) **0.7707**, Random
  Forest **0.7701**, logistic (baseline) **0.7696**. The champion
  (HistGradientBoosting) won outright — its margin over XGBoost (0.0043)
  exceeded the 0.001 near-tie band, so the recall tie-break was not needed.
- Test AUC tells the same story: HistGradientBoosting **0.7780**, XGBoost
  **0.7753**, Random Forest **0.7648**, logistic (balanced) **0.7612**.
- Random Forest did **not** beat balanced logistic regression on CV AUC
  (0.7701 vs 0.7707): bagging alone added no ranking power here, while
  sequential boosting did. This is a statement about this comparison with
  these settings, not a general ranking of algorithms.

## Finding 3 — Balancing trades precision for recall; the threshold is a policy choice

Every balanced model catches more defaults and raises more false alarms. The
trade-off is large, consistent, and driven by the decision threshold and class
weighting — not by ranking quality (AUC barely moves).

- Logistic baseline vs balanced on the test set (notebook 03): recall
  **0.3561 → 0.5907**, precision **0.6505 → 0.4572**, AUC **0.7593 → 0.7612**.
- Champion (HistGradientBoosting) at threshold 0.5: recall **0.6097**,
  precision **0.4682**. Of 1,991 actual defaults it catches 1,214 and misses
  **777 (39.0%)**; of the 2,593 clients it flags, **1,379 (53.2%)** did not
  default.
- Random Forest sits at the other end of the balanced group: precision
  **0.5500** but recall only **0.4892**.

Where to sit on this trade-off depends on the cost of a missed default versus
a false alarm — a business decision. The model supplies the ranking and the
probabilities; threshold 0.5 in this project is a reporting convention, not a
recommendation.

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
- Permutation importance (notebook 03): `utilisation_1` **0.0132** (3rd),
  `LIMIT_BAL` **0.0039**, `BILL_AMT1` **0.0047**; by contrast `SEX` **0.0003**,
  `AGE` **0.0003**, `education_label` **0.0010**, `marriage_label` **0.0004**.
  Recent payment amounts (`PAY_AMT2` 0.0073, `PAY_AMT3` 0.0026, `PAY_AMT1`
  0.0023) carry more weight than any demographic field.

## Finding 5 — Individual probabilities demonstrate the method; aggregate metrics judge the model

Two out-of-sample clients show what the model output looks like for one person
(notebook 03, section 5; both clients are in the test set):

- **ID 4388** (actual: defaulted) — six consecutive delayed months, worst
  delay 8 months, utilisation 1.252 (bill above the limit), six-month
  repayment ratio 0.000. Champion probability **86.4%** → flagged, correct.
  (70/30 logistic balanced: 99.8%, also correct.)
- **ID 6782** (actual: did not default) — no delays, utilisation 0.165,
  six-month repayment ratio 0.745. Champion probability **7.2%** → not
  flagged, correct. (70/30 logistic balanced: 7.8%, also correct.)

Both examples are classified correctly, and the champion's probabilities are
less extreme than logistic regression's (86.4% vs 99.8% for ID 4388) — tree
ensembles average leaf outcomes, while logistic regression extrapolates its
linear score. One more reading caution: because the champion is class-balanced,
its probabilities are **risk scores, not calibrated frequencies** — across the
test set its mean predicted probability is 0.42 against an actual default rate
of 0.22, and in its highest-risk decile it predicts 0.879 where the actual rate
is 0.699. The unweighted logistic baseline is the best calibrated of the five
models (mean predicted 0.220, Brier score 0.1392). Balancing buys recall by
shifting probabilities upward; the ranking (AUC) is what the champion was
selected for. But two correct examples prove nothing about the model: across
the full test set the champion still misses 39.0% of defaults and flags 1,379
clients who repay (Finding 3). The examples demonstrate how a probability is
produced and read; the CV and test metrics are the evidence for how well the
model works.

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
  recall tie-break within 0.001).
- Numbers: `reports/model_results.csv` (80/20 and 70/30 generations,
  labelled), `reports/model_predictions.csv`, `reports/confusion_matrix.csv`.
