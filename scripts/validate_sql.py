"""Enforceable validation for the full SQL pipeline, 01-05.

The SQL files print check queries, but a printed row cannot fail a run.
This runner executes SQL 01 to 05 against a fresh DuckDB file, then
asserts the documented invariants and exits non-zero on failure:

- SQL 01-03 invariants (row counts, nulls, target counts, recoded
  category counts, negative-bill flags);
- the 05_validation.sql results table holds exactly 43 checks with
  zero FAIL rows (sections A, B and C);
- credit_raw, credit_clean and credit_features each hold 30,000 rows;
- the SQL / pandas reconciliation (section C) reports 0 mismatches.

05_validation.sql on its own only prints PASS / FAIL rows, which a CI
job would treat as success. This runner is what turns a FAIL row into
a non-zero exit status, so the smoke test and GitHub Actions run it.

Usage (from the project root):
    python scripts/validate_sql.py [--db data/credit_default.duckdb]

The interim CSV (data/interim/credit_raw.csv) is generated from the
tracked TSV first if it is missing, using src/data_loading.py.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

import duckdb  # noqa: E402

from data_loading import assert_raw_schema, load_raw_tsv, write_interim_csv  # noqa: E402

EXPECTED = {
    "row_count": 30_000,
    "id_unique": 30_000,
    "null_total": 0,
    "default_1": 6_636,
    "default_0": 23_364,
    "clean_row_count": 30_000,
    "education_code_4": 468,
    "marriage_code_3": 377,
    "has_negative_bill_amt_1": 1_930,
}

SQL_FILES = [
    "01_create_raw.sql",
    "02_profile_checks.sql",
    "03_clean.sql",
    "04_features.sql",
    "05_validation.sql",
]

EXPECTED_VALIDATION_CHECKS = 43


def run_sql_file(con, path):
    con.execute(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=None, help="DuckDB file (default: temp file)")
    args = parser.parse_args()

    # SQL paths (data/interim/..., data/processed/...) are project-root
    # relative, so run from the project root whatever the caller did.
    os.chdir(PROJECT_ROOT)

    tsv = PROJECT_ROOT / "raw data" / "Default of Credit Card Clients.tsv"
    if not tsv.exists():
        print(f"FAIL: tracked raw TSV not found: {tsv}")
        return 1
    df = load_raw_tsv(tsv)
    assert_raw_schema(df)
    interim = PROJECT_ROOT / "data" / "interim" / "credit_raw.csv"
    if not interim.exists():
        write_interim_csv(df, PROJECT_ROOT)
        print(f"Generated interim CSV: {interim}")

    db_path = args.db or str(Path(tempfile.mkdtemp()) / "validate.duckdb")
    con = duckdb.connect(db_path)
    failures = []
    try:
        for name in SQL_FILES:
            run_sql_file(con, PROJECT_ROOT / "sql" / name)
            print(f"Executed sql/{name}")

        # SQL 01-03 invariants.
        checks = {}
        checks["row_count"] = con.execute("SELECT COUNT(*) FROM credit_raw").fetchone()[0]
        checks["id_unique"] = con.execute("SELECT COUNT(DISTINCT ID) FROM credit_raw").fetchone()[0]
        cols = [r[1] for r in con.execute("PRAGMA table_info('credit_raw')").fetchall()]
        null_sql = " + ".join(f"SUM(CASE WHEN \"{c}\" IS NULL THEN 1 ELSE 0 END)" for c in cols)
        checks["null_total"] = con.execute(f"SELECT {null_sql} FROM credit_raw").fetchone()[0]
        checks["default_1"] = con.execute(
            "SELECT SUM(default_payment_next_month) FROM credit_raw").fetchone()[0]
        checks["default_0"] = con.execute(
            "SELECT SUM(1 - default_payment_next_month) FROM credit_raw").fetchone()[0]
        checks["clean_row_count"] = con.execute("SELECT COUNT(*) FROM credit_clean").fetchone()[0]
        checks["education_code_4"] = con.execute(
            "SELECT COUNT(*) FROM credit_clean WHERE education_code = 4").fetchone()[0]
        checks["marriage_code_3"] = con.execute(
            "SELECT COUNT(*) FROM credit_clean WHERE marriage_code = 3").fetchone()[0]
        checks["has_negative_bill_amt_1"] = con.execute(
            "SELECT COUNT(*) FROM credit_clean WHERE has_negative_bill_amt = 1").fetchone()[0]
        # Target domain and clean/raw agreement.
        domain = con.execute(
            "SELECT DISTINCT default_payment_next_month FROM credit_clean ORDER BY 1").fetchall()
        assert [r[0] for r in domain] == [0, 1], f"target domain must be [0, 1], got {domain}"
        clean_default = con.execute(
            "SELECT SUM(default_payment_next_month) FROM credit_clean").fetchone()[0]
        assert clean_default == 6_636, f"clean default_1 must be 6636, got {clean_default}"
        neg_dist = con.execute(
            "SELECT negative_bill_months_cnt, COUNT(*) FROM credit_clean "
            "GROUP BY 1 ORDER BY 1").fetchall()
        assert dict(neg_dist) == {0: 28_070, 1: 993, 2: 412, 3: 240, 4: 118, 5: 79, 6: 88}, (
            f"negative_bill_months_cnt distribution differs: {neg_dist}"
        )

        for name, expected in EXPECTED.items():
            got = checks.get(name)
            status = "OK " if got == expected else "FAIL"
            print(f"{status} {name}: got {got}, expected {expected}")
            if got != expected:
                failures.append(name)

        # Full-pipeline assertions (SQL 04-05).
        for table in ("credit_raw", "credit_clean", "credit_features"):
            n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            status = "OK " if n == 30_000 else "FAIL"
            print(f"{status} {table}_row_count: got {n}, expected 30000")
            if n != 30_000:
                failures.append(f"{table}_row_count")

        total_checks = con.execute(
            "SELECT COUNT(*) FROM validation_results").fetchone()[0]
        status = "OK " if total_checks == EXPECTED_VALIDATION_CHECKS else "FAIL"
        print(f"{status} validation_check_count: got {total_checks}, "
              f"expected {EXPECTED_VALIDATION_CHECKS}")
        if total_checks != EXPECTED_VALIDATION_CHECKS:
            failures.append("validation_check_count")

        fail_rows = con.execute(
            "SELECT check_name, expected, actual FROM validation_results "
            "WHERE status = 'FAIL' ORDER BY check_name").fetchall()
        status = "OK " if not fail_rows else "FAIL"
        print(f"{status} validation_fail_count: got {len(fail_rows)}, expected 0")
        for name, expected, actual in fail_rows:
            print(f"  FAIL {name}: expected {expected}, actual {actual}")
            failures.append(name)

        recon_fails = con.execute(
            "SELECT COUNT(*) FROM validation_results "
            "WHERE check_name LIKE 'C%' AND status = 'FAIL'").fetchone()[0]
        status = "OK " if recon_fails == 0 else "FAIL"
        print(f"{status} sql_pandas_reconciliation_fails: got {recon_fails}, expected 0")
        if recon_fails != 0:
            failures.append("sql_pandas_reconciliation")
    finally:
        con.close()

    if failures:
        print(f"VALIDATION FAILED: {failures}")
        return 1
    print("SQL 01-05 full-pipeline validation passed (43 checks, 0 FAIL).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
