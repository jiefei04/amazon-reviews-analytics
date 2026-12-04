"""Load the analysis notebook's result CSVs into AMAZON_REVIEWS.APP.

These two results are computed in Python (Fisher exact tests with
Benjamini-Hochberg adjustment, and TF-IDF phrase scores), so they are loaded
as tables rather than rebuilt in SQL:

    data/local/march_2023_statistical_tests.csv -> APP.MARCH_2023_TESTS
    data/local/text_phrase_tfidf.csv            -> APP.TEXT_PHRASE_TFIDF

Re-runnable: each table is replaced.

Usage (credentials come from environment variables, see .env.example):
    SNOWFLAKE_ROLE=APP_BUILDER python scripts/load_analysis_results.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.repository import LOCAL_DIR, SnowflakeRepository  # noqa: E402

TABLES = {
    "MARCH_2023_TESTS": "march_2023_statistical_tests.csv",
    "TEXT_PHRASE_TFIDF": "text_phrase_tfidf.csv",
}


def main() -> None:
    from snowflake.connector.pandas_tools import write_pandas

    repo = SnowflakeRepository(schema="APP")
    conn = repo._connect()

    tests = pd.read_csv(LOCAL_DIR / TABLES["MARCH_2023_TESTS"], encoding="utf-8-sig")
    tests["MONTH_START"] = pd.to_datetime(tests["MONTH_START"]).dt.date
    tests["passes_bh_005"] = tests["passes_bh_005"].astype(str).str.lower().eq("true")
    assert len(tests) == 9993, len(tests)
    assert int(tests["passes_bh_005"].sum()) == 16
    assert not tests.duplicated(["CATEGORY", "PARENT_ASIN", "MONTH_START"]).any()

    phrases = pd.read_csv(LOCAL_DIR / TABLES["TEXT_PHRASE_TFIDF"], encoding="utf-8-sig")

    for table, df in (("MARCH_2023_TESTS", tests), ("TEXT_PHRASE_TFIDF", phrases)):
        df = df.copy()
        df.columns = [c.upper() for c in df.columns]
        ok, _, nrows, _ = write_pandas(
            conn, df, table_name=table, database=repo.db, schema="APP",
            auto_create_table=True, overwrite=True, use_logical_type=True,
        )
        print(f"{table}: loaded={ok} rows={nrows}")

    check = repo.query(
        "SELECT COUNT(*) AS n, COUNT_IF(passes_bh_005) AS sig FROM APP.MARCH_2023_TESTS"
    )
    print(check.to_string(index=False))


if __name__ == "__main__":
    main()
