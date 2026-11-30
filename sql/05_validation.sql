-- ============================================================================
-- 05_validation.sql — Validate the whole SQL pipeline, zero tolerance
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
--   Run every reconciliation check and print PASS / FAIL per check. It is
--   read-only except for one session-scoped TEMP TABLE that holds the
--   results; it never modifies credit_raw, credit_clean or credit_features.
--   Run it last, after 04_features.sql, or via run_all.sql (01 -> 05).
--
-- Zero-tolerance rule (Jensen v2 decision c):
--   Shared columns must match exactly: row count 30,000, defaults 6,636,
--   default rate 22.12%, pay_ratio_1 null 2,598, pay_ratio_avg null 1,071,
--   utilisation_1 null 0. Numeric derived columns must match the pandas
--   file within 6 decimal places; beyond that is FAIL. The SQL output is
--   the source of truth — if a check fails, fix the SQL, not the numbers.
--
-- How the pandas cross-check works (section C):
--   The pandas credit_features.csv (the file notebook 02 trained on) is
--   read as a TEMP VIEW and joined to credit_features on ID. Integer and
--   text columns must be exactly equal (IS DISTINCT FROM). The three DOUBLE
--   ratio columns must agree within 0.000001, with NULL matching NULL.
--   The path is relative to the project root, the same convention as
--   01_create_raw.sql reading data/interim/credit_raw.csv.
--
-- Sections:
--   A. Pipeline invariants (raw -> clean -> features, counts and target).
--   B. Feature nulls, denominator flags and the two SQL-only flag columns.
--   C. Pandas cross-check: all 35 shared non-key columns, mismatch count 0.
--   D. Overall verdict: fail_count must be 0. Any FAIL means credit_features
--      must not be used downstream until the cause is found and fixed.
-- ============================================================================

-- Load the pandas feature file for the section C cross-check.
CREATE OR REPLACE TEMP VIEW pandas_features AS
SELECT * FROM read_csv(
    'data/processed/credit_features.csv',
    header = true,
    columns = {
        'ID': 'INTEGER',
        'LIMIT_BAL': 'INTEGER',
        'SEX': 'INTEGER',
        'education_code': 'INTEGER',
        'education_label': 'VARCHAR',
        'marriage_code': 'INTEGER',
        'marriage_label': 'VARCHAR',
        'AGE': 'INTEGER',
        'BILL_AMT1': 'INTEGER', 'BILL_AMT2': 'INTEGER', 'BILL_AMT3': 'INTEGER',
        'BILL_AMT4': 'INTEGER', 'BILL_AMT5': 'INTEGER', 'BILL_AMT6': 'INTEGER',
        'PAY_AMT1': 'INTEGER', 'PAY_AMT2': 'INTEGER', 'PAY_AMT3': 'INTEGER',
        'PAY_AMT4': 'INTEGER', 'PAY_AMT5': 'INTEGER', 'PAY_AMT6': 'INTEGER',
        'pay_0_delay_months': 'INTEGER', 'pay_2_delay_months': 'INTEGER',
        'pay_3_delay_months': 'INTEGER', 'pay_4_delay_months': 'INTEGER',
        'pay_5_delay_months': 'INTEGER', 'pay_6_delay_months': 'INTEGER',
        'default_payment_next_month': 'INTEGER',
        'utilisation_1': 'DOUBLE', 'pay_ratio_1': 'DOUBLE', 'pay_ratio_avg': 'DOUBLE',
        'pay_ratio_1_denominator_le_0': 'INTEGER',
        'pay_ratio_avg_denominator_le_0': 'INTEGER',
        'max_delay_6m': 'INTEGER', 'delay_months_cnt': 'INTEGER',
        'consecutive_delay': 'INTEGER', 'bill_trend': 'INTEGER'
    }
);

CREATE OR REPLACE TEMP TABLE validation_results AS
-- Section A: pipeline invariants -------------------------------------------
SELECT 'A1_raw_row_count' AS check_name, 30000.0 AS expected,
       CAST(COUNT(*) AS DOUBLE) AS actual,
       CASE WHEN COUNT(*) = 30000 THEN 'PASS' ELSE 'FAIL' END AS status
FROM credit_raw
UNION ALL
SELECT 'A2_raw_id_unique', 30000.0, CAST(COUNT(DISTINCT ID) AS DOUBLE),
       CASE WHEN COUNT(DISTINCT ID) = 30000 THEN 'PASS' ELSE 'FAIL' END
FROM credit_raw
UNION ALL
SELECT 'A3_raw_default_1', 6636.0, CAST(SUM(default_payment_next_month) AS DOUBLE),
       CASE WHEN SUM(default_payment_next_month) = 6636 THEN 'PASS' ELSE 'FAIL' END
FROM credit_raw
UNION ALL
SELECT 'A4_clean_row_count', 30000.0, CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 30000 THEN 'PASS' ELSE 'FAIL' END
FROM credit_clean
UNION ALL
SELECT 'A5_clean_default_1', 6636.0, CAST(SUM(default_payment_next_month) AS DOUBLE),
       CASE WHEN SUM(default_payment_next_month) = 6636 THEN 'PASS' ELSE 'FAIL' END
FROM credit_clean
UNION ALL
SELECT 'A6_features_row_count', 30000.0, CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 30000 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'A7_features_id_unique', 30000.0, CAST(COUNT(DISTINCT ID) AS DOUBLE),
       CASE WHEN COUNT(DISTINCT ID) = 30000 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'A8_features_default_1', 6636.0, CAST(SUM(default_payment_next_month) AS DOUBLE),
       CASE WHEN SUM(default_payment_next_month) = 6636 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'A9_features_default_rate_pct', 22.12,
       ROUND(100.0 * SUM(default_payment_next_month) / COUNT(*), 2),
       CASE WHEN ROUND(100.0 * SUM(default_payment_next_month) / COUNT(*), 2) = 22.12
            THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
-- Section B: feature nulls, denominator flags, SQL-only flags --------------
UNION ALL
SELECT 'B1_pay_ratio_1_null', 2598.0,
       CAST(SUM(CASE WHEN pay_ratio_1 IS NULL THEN 1 ELSE 0 END) AS DOUBLE),
       CASE WHEN SUM(CASE WHEN pay_ratio_1 IS NULL THEN 1 ELSE 0 END) = 2598
            THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B2_pay_ratio_avg_null', 1071.0,
       CAST(SUM(CASE WHEN pay_ratio_avg IS NULL THEN 1 ELSE 0 END) AS DOUBLE),
       CASE WHEN SUM(CASE WHEN pay_ratio_avg IS NULL THEN 1 ELSE 0 END) = 1071
            THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B3_utilisation_1_null', 0.0,
       CAST(SUM(CASE WHEN utilisation_1 IS NULL THEN 1 ELSE 0 END) AS DOUBLE),
       CASE WHEN SUM(CASE WHEN utilisation_1 IS NULL THEN 1 ELSE 0 END) = 0
            THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B4_pay_ratio_1_flag_sum', 2598.0, CAST(SUM(pay_ratio_1_denominator_le_0) AS DOUBLE),
       CASE WHEN SUM(pay_ratio_1_denominator_le_0) = 2598 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B5_pay_ratio_avg_flag_sum', 1071.0, CAST(SUM(pay_ratio_avg_denominator_le_0) AS DOUBLE),
       CASE WHEN SUM(pay_ratio_avg_denominator_le_0) = 1071 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B6_has_negative_bill_amt_1', 1930.0, CAST(SUM(has_negative_bill_amt) AS DOUBLE),
       CASE WHEN SUM(has_negative_bill_amt) = 1930 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B7_negative_bill_months_cnt_sum', 3932.0, CAST(SUM(negative_bill_months_cnt) AS DOUBLE),
       CASE WHEN SUM(negative_bill_months_cnt) = 3932 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B8_consecutive_delay_range', 6.0, CAST(MAX(consecutive_delay) AS DOUBLE),
       CASE WHEN MIN(consecutive_delay) = 0 AND MAX(consecutive_delay) = 6
            THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B9_max_delay_6m_max', 8.0, CAST(MAX(max_delay_6m) AS DOUBLE),
       CASE WHEN MAX(max_delay_6m) = 8 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B10_delay_months_cnt_max', 6.0, CAST(MAX(delay_months_cnt) AS DOUBLE),
       CASE WHEN MAX(delay_months_cnt) = 6 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
UNION ALL
SELECT 'B11_derived_int_nulls', 0.0,
       CAST(SUM(CASE WHEN max_delay_6m IS NULL OR delay_months_cnt IS NULL
                      OR consecutive_delay IS NULL OR bill_trend IS NULL
                     THEN 1 ELSE 0 END) AS DOUBLE),
       CASE WHEN SUM(CASE WHEN max_delay_6m IS NULL OR delay_months_cnt IS NULL
                          OR consecutive_delay IS NULL OR bill_trend IS NULL
                         THEN 1 ELSE 0 END) = 0
            THEN 'PASS' ELSE 'FAIL' END
FROM credit_features
-- Section C: pandas cross-check (mismatch count must be 0) ------------------
-- Exact columns use IS DISTINCT FROM (NULL-safe). DOUBLE ratio columns use
-- a 0.000001 tolerance with NULL matching NULL.
UNION ALL
SELECT 'C00_pandas_row_count', 30000.0, CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 30000 THEN 'PASS' ELSE 'FAIL' END
FROM pandas_features
UNION ALL
SELECT 'C01_ids_only_in_sql', 0.0,
       CAST((SELECT COUNT(*) FROM credit_features s
             WHERE NOT EXISTS (SELECT 1 FROM pandas_features p WHERE p.ID = s.ID)) AS DOUBLE),
       CASE WHEN (SELECT COUNT(*) FROM credit_features s
                  WHERE NOT EXISTS (SELECT 1 FROM pandas_features p WHERE p.ID = s.ID)) = 0
            THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'C02_ids_only_in_pandas', 0.0,
       CAST((SELECT COUNT(*) FROM pandas_features p
             WHERE NOT EXISTS (SELECT 1 FROM credit_features s WHERE s.ID = p.ID)) AS DOUBLE),
       CASE WHEN (SELECT COUNT(*) FROM pandas_features p
                  WHERE NOT EXISTS (SELECT 1 FROM credit_features s WHERE s.ID = p.ID)) = 0
            THEN 'PASS' ELSE 'FAIL' END
UNION ALL
SELECT 'C03_LIMIT_BAL_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.LIMIT_BAL IS DISTINCT FROM p.LIMIT_BAL
UNION ALL
SELECT 'C04_SEX_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.SEX IS DISTINCT FROM p.SEX
UNION ALL
SELECT 'C05_education_code_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.education_code IS DISTINCT FROM p.education_code
UNION ALL
SELECT 'C06_education_label_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.education_label IS DISTINCT FROM p.education_label
UNION ALL
SELECT 'C07_marriage_code_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.marriage_code IS DISTINCT FROM p.marriage_code
UNION ALL
SELECT 'C08_marriage_label_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.marriage_label IS DISTINCT FROM p.marriage_label
UNION ALL
SELECT 'C09_AGE_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.AGE IS DISTINCT FROM p.AGE
UNION ALL
SELECT 'C10_BILL_AMT_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.BILL_AMT1 IS DISTINCT FROM p.BILL_AMT1
   OR s.BILL_AMT2 IS DISTINCT FROM p.BILL_AMT2
   OR s.BILL_AMT3 IS DISTINCT FROM p.BILL_AMT3
   OR s.BILL_AMT4 IS DISTINCT FROM p.BILL_AMT4
   OR s.BILL_AMT5 IS DISTINCT FROM p.BILL_AMT5
   OR s.BILL_AMT6 IS DISTINCT FROM p.BILL_AMT6
UNION ALL
SELECT 'C11_PAY_AMT_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.PAY_AMT1 IS DISTINCT FROM p.PAY_AMT1
   OR s.PAY_AMT2 IS DISTINCT FROM p.PAY_AMT2
   OR s.PAY_AMT3 IS DISTINCT FROM p.PAY_AMT3
   OR s.PAY_AMT4 IS DISTINCT FROM p.PAY_AMT4
   OR s.PAY_AMT5 IS DISTINCT FROM p.PAY_AMT5
   OR s.PAY_AMT6 IS DISTINCT FROM p.PAY_AMT6
UNION ALL
SELECT 'C12_delay_months_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.pay_0_delay_months IS DISTINCT FROM p.pay_0_delay_months
   OR s.pay_2_delay_months IS DISTINCT FROM p.pay_2_delay_months
   OR s.pay_3_delay_months IS DISTINCT FROM p.pay_3_delay_months
   OR s.pay_4_delay_months IS DISTINCT FROM p.pay_4_delay_months
   OR s.pay_5_delay_months IS DISTINCT FROM p.pay_5_delay_months
   OR s.pay_6_delay_months IS DISTINCT FROM p.pay_6_delay_months
UNION ALL
SELECT 'C13_target_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.default_payment_next_month IS DISTINCT FROM p.default_payment_next_month
UNION ALL
SELECT 'C14_utilisation_1_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE (s.utilisation_1 IS NULL AND p.utilisation_1 IS NOT NULL)
   OR (s.utilisation_1 IS NOT NULL AND p.utilisation_1 IS NULL)
   OR (s.utilisation_1 IS NOT NULL AND p.utilisation_1 IS NOT NULL
       AND ABS(s.utilisation_1 - p.utilisation_1) > 0.000001)
UNION ALL
SELECT 'C15_pay_ratio_1_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE (s.pay_ratio_1 IS NULL AND p.pay_ratio_1 IS NOT NULL)
   OR (s.pay_ratio_1 IS NOT NULL AND p.pay_ratio_1 IS NULL)
   OR (s.pay_ratio_1 IS NOT NULL AND p.pay_ratio_1 IS NOT NULL
       AND ABS(s.pay_ratio_1 - p.pay_ratio_1) > 0.000001)
UNION ALL
SELECT 'C16_pay_ratio_avg_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE (s.pay_ratio_avg IS NULL AND p.pay_ratio_avg IS NOT NULL)
   OR (s.pay_ratio_avg IS NOT NULL AND p.pay_ratio_avg IS NULL)
   OR (s.pay_ratio_avg IS NOT NULL AND p.pay_ratio_avg IS NOT NULL
       AND ABS(s.pay_ratio_avg - p.pay_ratio_avg) > 0.000001)
UNION ALL
SELECT 'C17_pay_ratio_1_flag_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.pay_ratio_1_denominator_le_0 IS DISTINCT FROM p.pay_ratio_1_denominator_le_0
UNION ALL
SELECT 'C18_pay_ratio_avg_flag_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.pay_ratio_avg_denominator_le_0 IS DISTINCT FROM p.pay_ratio_avg_denominator_le_0
UNION ALL
SELECT 'C19_max_delay_6m_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.max_delay_6m IS DISTINCT FROM p.max_delay_6m
UNION ALL
SELECT 'C20_delay_months_cnt_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.delay_months_cnt IS DISTINCT FROM p.delay_months_cnt
UNION ALL
SELECT 'C21_consecutive_delay_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.consecutive_delay IS DISTINCT FROM p.consecutive_delay
UNION ALL
SELECT 'C22_bill_trend_mismatch', 0.0,
       CAST(COUNT(*) AS DOUBLE),
       CASE WHEN COUNT(*) = 0 THEN 'PASS' ELSE 'FAIL' END
FROM credit_features s JOIN pandas_features p USING (ID)
WHERE s.bill_trend IS DISTINCT FROM p.bill_trend;

-- Section D: full results (FAILs first), then the overall verdict ------------
SELECT check_name, expected, actual, status
FROM validation_results
ORDER BY CASE WHEN status = 'FAIL' THEN 0 ELSE 1 END, check_name;

SELECT COUNT(*) AS fail_count,
       CASE WHEN COUNT(*) = 0 THEN 'ALL CHECKS PASSED'
            ELSE 'FAILURES PRESENT — DO NOT USE credit_features UNTIL FIXED'
       END AS verdict
FROM validation_results
WHERE status = 'FAIL';
