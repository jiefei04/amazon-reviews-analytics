-- =====================================================================
-- 01_create_result_tables.sql
-- Tables for the analysis notebook's Python results (Fisher + BH tests,
-- TF-IDF phrases). Load data/local/*.csv into them with Snowsight
-- "Load Data" (skip header, double-quote enclosure), or run
-- scripts/load_analysis_results.py. Re-runnable.
-- =====================================================================
USE ROLE APP_BUILDER;
USE WAREHOUSE TEAM_WH;
USE SCHEMA AMAZON_REVIEWS.APP;

CREATE OR REPLACE TABLE MARCH_2023_TESTS (
    CATEGORY VARCHAR, PARENT_ASIN VARCHAR, MONTH_START DATE,
    PREV_N_REVIEWS NUMBER, PREV_N_LOW NUMBER, N_REVIEWS NUMBER, N_LOW NUMBER,
    LOW_SHARE_CHANGE FLOAT, Z_SCORE FLOAT, P_VALUE FLOAT, Q_VALUE_BH FLOAT,
    INCREASE_PP FLOAT, PASSES_BH_005 BOOLEAN
);

CREATE OR REPLACE TABLE TEXT_PHRASE_TFIDF (
    PHRASE VARCHAR, LOW_MEAN_TFIDF FLOAT, HIGH_MEAN_TFIDF FLOAT,
    LOW_MINUS_HIGH FLOAT, LOW_REVIEW_COUNT NUMBER, HIGH_REVIEW_COUNT NUMBER
);

-- After loading: expect 9993 / 16 and 2818
SELECT 'tests' AS t, COUNT(*) AS n, COUNT_IF(passes_bh_005) AS sig FROM MARCH_2023_TESTS
UNION ALL
SELECT 'phrases', COUNT(*), NULL FROM TEXT_PHRASE_TFIDF;
