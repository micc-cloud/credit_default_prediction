-- ============================================================================
-- run_all.sql — Run the whole SQL pipeline in order (01 -> 05)
-- Project: Credit Card Default Prediction
-- Dialect: DuckDB
-- Approval: SQL technical proposal v2 approved by the user on 2026-11-25 23:12.
--           All five files are complete and merged to main (PR #3,
--           merge commit 38eea3c2).
--
-- Usage (DuckDB CLI, from the project root):
--   duckdb data/credit_default.duckdb < sql/run_all.sql
--   — or, inside an interactive duckdb session:  .read sql/run_all.sql
--
--   The .read paths below are relative to the project root. Do not run this
--   file from inside the sql/ directory; the paths will not resolve.
--   Verified end-to-end with the DuckDB CLI v1.5.6 on 2026-12-02 (exit 0,
--   all 43 validation checks PASS, fail_count 0, three tables at 30,000
--   rows each); scripts/validate_sql.py re-runs the same pipeline in CI.
--
-- What runs, in order:
--   01_create_raw.sql      — build credit_raw from data/interim/credit_raw.csv
--   02_profile_checks.sql  — read-only profiling of credit_raw (16 checks)
--   03_clean.sql           — build credit_clean from credit_raw
--   04_features.sql        — build credit_features from credit_clean
--   05_validation.sql      — zero-tolerance validation; the final query must
--                             print fail_count = 0, 'ALL CHECKS PASSED'
--
-- Expected end state after a clean run:
--   credit_raw / credit_clean / credit_features: 30,000 rows each,
--   defaults 6,636 (22.12%); pay_ratio_1 null 2,598; pay_ratio_avg null
--   1,071; utilisation_1 null 0; validation fail_count 0.
--
-- Reruns are safe: 01, 03 and 04 use CREATE OR REPLACE TABLE, and 05 uses
--   a session-scoped TEMP TABLE / TEMP VIEW only. 02 is read-only.
-- ============================================================================

.read sql/01_create_raw.sql
.read sql/02_profile_checks.sql
.read sql/03_clean.sql
.read sql/04_features.sql
.read sql/05_validation.sql
