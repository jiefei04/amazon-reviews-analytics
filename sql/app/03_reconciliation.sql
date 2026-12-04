-- =====================================================================
-- 03_reconciliation.sql   Prove the numbers: GOLD vs APP
-- Writes one row per check into APP.RECONCILIATION (shown in the app).
-- Re-runnable.
-- =====================================================================
USE ROLE APP_BUILDER;
USE WAREHOUSE TEAM_WH;
USE SCHEMA AMAZON_REVIEWS.APP;

CREATE OR REPLACE TABLE RECONCILIATION AS
WITH
gold_fact AS (
    SELECT COUNT(*) AS n, SUM(rating) AS rating_sum, COUNT_IF(is_low) AS n_low
    FROM AMAZON_REVIEWS.GOLD.FACT_REVIEWS
),
app_month AS (
    SELECT SUM(review_count) AS n, SUM(rating_sum) AS rating_sum, SUM(low_rating_count) AS n_low
    FROM CATEGORY_MONTH
),
app_cat AS (
    SELECT SUM(review_count) AS n, SUM(star_1 + star_2) AS n_low FROM CATEGORY_SUMMARY
),
gold_window AS (
    SELECT COUNT(*) AS n FROM AMAZON_REVIEWS.GOLD.FACT_REVIEWS
    WHERE review_date >= '2022-04-01'::DATE AND review_date < '2023-04-01'::DATE
),
app_window AS (SELECT SUM(review_count) AS n FROM VERIFIED_SUMMARY),
gold_products AS (
    SELECT COUNT(*) AS n FROM AMAZON_REVIEWS.GOLD.DIM_PRODUCT WHERE is_current
),
app_products AS (SELECT SUM(product_count) AS n FROM PRODUCT_QUALITY),
gold_eligible AS (
    SELECT COUNT(*) AS n FROM AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH
    WHERE month_start = '2023-03-01'::DATE AND is_eligible
),
gold_eligible_counts AS (
    SELECT SUM(n_reviews) AS n_reviews, SUM(n_low) AS n_low
    FROM AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH
    WHERE month_start = '2023-03-01'::DATE AND is_eligible
),
app_tests AS (
    SELECT COUNT(*) AS n, SUM(n_reviews) AS n_reviews, SUM(n_low) AS n_low,
           COUNT_IF(passes_bh_005) AS n_sig
    FROM MARCH_2023_TESTS
)
SELECT check_name, gold_value, app_value,
       gold_value = app_value AS passed,
       CURRENT_TIMESTAMP()    AS checked_at
FROM (
    SELECT 'Reviews: FACT_REVIEWS vs CATEGORY_MONTH' AS check_name, g.n AS gold_value, a.n AS app_value FROM gold_fact g, app_month a
    UNION ALL SELECT 'Rating sum: FACT_REVIEWS vs CATEGORY_MONTH', g.rating_sum, a.rating_sum FROM gold_fact g, app_month a
    UNION ALL SELECT 'Low ratings: FACT_REVIEWS vs CATEGORY_MONTH', g.n_low, a.n_low FROM gold_fact g, app_month a
    UNION ALL SELECT 'Reviews: FACT_REVIEWS vs CATEGORY_SUMMARY', g.n, a.n FROM gold_fact g, app_cat a
    UNION ALL SELECT 'Low ratings: FACT_REVIEWS vs CATEGORY_SUMMARY', g.n_low, a.n_low FROM gold_fact g, app_cat a
    UNION ALL SELECT 'Reviews Apr22-Mar23: FACT_REVIEWS vs VERIFIED_SUMMARY', g.n, a.n FROM gold_window g, app_window a
    UNION ALL SELECT 'Current products: DIM_PRODUCT vs PRODUCT_QUALITY', g.n, a.n FROM gold_products g, app_products a
    UNION ALL SELECT 'Mar 2023 eligible comparisons: FACT_PRODUCT_MONTH vs tests', g.n, a.n FROM gold_eligible g, app_tests a
    UNION ALL SELECT 'Mar 2023 reviews in comparisons: FACT_PRODUCT_MONTH vs tests', g.n_reviews, a.n_reviews FROM gold_eligible_counts g, app_tests a
    UNION ALL SELECT 'Mar 2023 low ratings in comparisons: FACT_PRODUCT_MONTH vs tests', g.n_low, a.n_low FROM gold_eligible_counts g, app_tests a
    UNION ALL SELECT 'BH-significant products (expected 16)', 16, a.n_sig FROM app_tests a
    UNION ALL SELECT 'Watchlist products vs tests', (SELECT COUNT(*) FROM WATCHLIST_PRODUCTS), a.n FROM app_tests a
);

SELECT * FROM RECONCILIATION ORDER BY passed, check_name;
