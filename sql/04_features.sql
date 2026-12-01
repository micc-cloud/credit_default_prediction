-- ============================================================================
-- 04_features.sql — Build the feature table credit_features
-- Project: Credit Card Default Prediction
-- Dialect: DuckDB (single local file: data/credit_default.duckdb)
-- Approval: SQL technical proposal v2 approved by the user on 2026-11-25 23:12.
--           This file needs Jensen's review and the user's approval to count
--           as complete (original approval gate — the overnight exemption of
--           2026-11-26 00:13 covered Part 1 only, not 04–05).
--           Do not push to GitHub until Jensen has reviewed it and the user
--           has approved it.
--
-- What this file does:
--   Build credit_features from credit_clean. All feature engineering happens
--   here. credit_clean is never modified. No rows are deleted (30,000 in,
--   30,000 out). Definitions are identical to notebook 01 (cells 16–17) and
--   to src/features.py, the pandas single source of truth.
--
-- Columns (38 total):
--   The first 36 columns are the pandas credit_features.csv columns, in the
--   same order and with the same names, so the SQL table reconciles 1:1 with
--   the file the model in notebook 02 was trained on (see 05_validation.sql).
--   The last 2 columns are SQL-only extras, carried over from 03_clean.sql
--   per Jensen v2 decision (b). The pandas feature table does not have them
--   yet (src/features.py says adding them there is a roadmap item), so they
--   are appended at the end instead of interleaved, keeping the first 36
--   columns positionally identical to pandas.
--     37. has_negative_bill_amt (0/1)
--     38. negative_bill_months_cnt (0–6)
--
-- Derived features (notebook 01 cell 16 — 7 features + 2 ratio flags):
--   utilisation_1 = BILL_AMT1 / LIMIT_BAL. LIMIT_BAL is always > 0
--     (10,000–1,000,000), so this is never missing. Expected nulls: 0.
--   pay_ratio_1 = PAY_AMT1 / BILL_AMT1 when BILL_AMT1 > 0, else missing.
--     Expected nulls: 2,598.
--   pay_ratio_avg = sum(PAY_AMT1..6) / sum(BILL_AMT1..6) when the bill
--     total > 0, else missing. Expected nulls: 1,071.
--   pay_ratio_1_denominator_le_0 = 1 when BILL_AMT1 <= 0, else 0.
--     Its sum must equal the pay_ratio_1 null count (2,598).
--   pay_ratio_avg_denominator_le_0 = 1 when sum(BILL_AMT1..6) <= 0, else 0.
--     Its sum must equal the pay_ratio_avg null count (1,071).
--   max_delay_6m = maximum of the six pay_*_delay_months values.
--   delay_months_cnt = number of months with delay >= 1 in six months.
--   consecutive_delay = consecutive months with delay >= 1 starting from
--     the most recent month (PAY_0), stopping at the first break (the first
--     month with delay 0). Implemented as a nested CASE: the first month
--     below 1 decides the count; if all six months are >= 1, the count is 6.
--   bill_trend = BILL_AMT1 - BILL_AMT6. Negative means the bill shrank
--     over the six months; positive means it grew.
--
-- Why CAST to DOUBLE for the ratios:
--   Current DuckDB already returns DOUBLE for `/` (5 / 2 = 2.5; `//` is
--   the integer-division operator). The explicit CAST is kept anyway:
--   it pins the result type instead of depending on one engine's
--   default, keeps the SQL portable to engines where integer division
--   truncates, and makes the zero-tolerance reconciliation against
--   pandas float64 unambiguous. Explicit type control, not a workaround
--   for DuckDB behaviour.
--
-- What this file does NOT do:
--   - No imputation. Missing ratios stay missing here. Imputation (if any)
--     belongs to the modelling notebook, after the train/test split, and is
--     not part of this SQL layer. (Notebook 02's fix: the imputer is fitted
--     on training data only.)
--   - No target leakage. Every derived feature uses only data from April–
--     September 2005; default_payment_next_month is never used as an input.
--   - No changes to credit_clean, credit_raw, or any pandas file.
-- ============================================================================

CREATE OR REPLACE TABLE credit_features AS
SELECT
    ID,
    LIMIT_BAL,
    SEX,
    education_code,
    education_label,
    marriage_code,
    marriage_label,
    AGE,
    BILL_AMT1,
    BILL_AMT2,
    BILL_AMT3,
    BILL_AMT4,
    BILL_AMT5,
    BILL_AMT6,
    PAY_AMT1,
    PAY_AMT2,
    PAY_AMT3,
    PAY_AMT4,
    PAY_AMT5,
    PAY_AMT6,
    pay_0_delay_months,
    pay_2_delay_months,
    pay_3_delay_months,
    pay_4_delay_months,
    pay_5_delay_months,
    pay_6_delay_months,
    default_payment_next_month,
    -- utilisation_1: BILL_AMT1 / LIMIT_BAL (LIMIT_BAL > 0 always, never NULL).
    CAST(BILL_AMT1 AS DOUBLE) / LIMIT_BAL AS utilisation_1,
    -- pay_ratio_1: PAY_AMT1 / BILL_AMT1 when BILL_AMT1 > 0, else missing.
    CASE
        WHEN BILL_AMT1 > 0 THEN CAST(PAY_AMT1 AS DOUBLE) / BILL_AMT1
        ELSE NULL
    END AS pay_ratio_1,
    -- pay_ratio_avg: sum(PAY_AMT) / sum(BILL_AMT) when the bill total > 0.
    CASE
        WHEN BILL_AMT1 + BILL_AMT2 + BILL_AMT3 + BILL_AMT4 + BILL_AMT5 + BILL_AMT6 > 0
        THEN CAST(PAY_AMT1 + PAY_AMT2 + PAY_AMT3 + PAY_AMT4 + PAY_AMT5 + PAY_AMT6 AS DOUBLE)
           / (BILL_AMT1 + BILL_AMT2 + BILL_AMT3 + BILL_AMT4 + BILL_AMT5 + BILL_AMT6)
        ELSE NULL
    END AS pay_ratio_avg,
    -- Denominator flags (must equal the missing counts above).
    CASE WHEN BILL_AMT1 <= 0 THEN 1 ELSE 0 END AS pay_ratio_1_denominator_le_0,
    CASE
        WHEN BILL_AMT1 + BILL_AMT2 + BILL_AMT3 + BILL_AMT4 + BILL_AMT5 + BILL_AMT6 <= 0
        THEN 1 ELSE 0
    END AS pay_ratio_avg_denominator_le_0,
    -- max_delay_6m: worst delay in six months (delay columns are never NULL).
    GREATEST(
        pay_0_delay_months, pay_2_delay_months, pay_3_delay_months,
        pay_4_delay_months, pay_5_delay_months, pay_6_delay_months
    ) AS max_delay_6m,
    -- delay_months_cnt: months with delay >= 1.
    (CASE WHEN pay_0_delay_months >= 1 THEN 1 ELSE 0 END
   + CASE WHEN pay_2_delay_months >= 1 THEN 1 ELSE 0 END
   + CASE WHEN pay_3_delay_months >= 1 THEN 1 ELSE 0 END
   + CASE WHEN pay_4_delay_months >= 1 THEN 1 ELSE 0 END
   + CASE WHEN pay_5_delay_months >= 1 THEN 1 ELSE 0 END
   + CASE WHEN pay_6_delay_months >= 1 THEN 1 ELSE 0 END) AS delay_months_cnt,
    -- consecutive_delay: run of delays from PAY_0, stopping at first break.
    CASE
        WHEN pay_0_delay_months < 1 THEN 0
        WHEN pay_2_delay_months < 1 THEN 1
        WHEN pay_3_delay_months < 1 THEN 2
        WHEN pay_4_delay_months < 1 THEN 3
        WHEN pay_5_delay_months < 1 THEN 4
        WHEN pay_6_delay_months < 1 THEN 5
        ELSE 6
    END AS consecutive_delay,
    -- bill_trend: BILL_AMT1 - BILL_AMT6.
    BILL_AMT1 - BILL_AMT6 AS bill_trend,
    -- SQL-only extras, carried from 03_clean.sql (Jensen v2 decision b).
    -- Not in the pandas feature table yet; appended at the end so the first
    -- 36 columns stay positionally identical to pandas.
    has_negative_bill_amt,
    negative_bill_months_cnt
FROM credit_clean;

-- Post-build spot checks (must all pass before moving to 05_validation.sql):
--   row_count = 30,000; default_1 = 6,636;
--   pay_ratio_1 null = 2,598; pay_ratio_avg null = 1,071;
--   utilisation_1 null = 0; denominator flag sums = 2,598 / 1,071;
--   has_negative_bill_amt = 1 for 1,930 rows.
SELECT 'features_row_count' AS check_name, COUNT(*) AS value FROM credit_features
UNION ALL
SELECT 'features_default_1', SUM(default_payment_next_month) FROM credit_features
UNION ALL
SELECT 'pay_ratio_1_null', SUM(CASE WHEN pay_ratio_1 IS NULL THEN 1 ELSE 0 END) FROM credit_features
UNION ALL
SELECT 'pay_ratio_avg_null', SUM(CASE WHEN pay_ratio_avg IS NULL THEN 1 ELSE 0 END) FROM credit_features
UNION ALL
SELECT 'utilisation_1_null', SUM(CASE WHEN utilisation_1 IS NULL THEN 1 ELSE 0 END) FROM credit_features
UNION ALL
SELECT 'pay_ratio_1_flag_sum', SUM(pay_ratio_1_denominator_le_0) FROM credit_features
UNION ALL
SELECT 'pay_ratio_avg_flag_sum', SUM(pay_ratio_avg_denominator_le_0) FROM credit_features
UNION ALL
SELECT 'has_negative_bill_amt_1', SUM(has_negative_bill_amt) FROM credit_features
UNION ALL
SELECT 'consecutive_delay_max', MAX(consecutive_delay) FROM credit_features
UNION ALL
SELECT 'max_delay_6m_max', MAX(max_delay_6m) FROM credit_features;
