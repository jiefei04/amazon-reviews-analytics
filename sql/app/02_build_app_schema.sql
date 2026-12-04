-- =====================================================================
-- 02_build_app_schema.sql   (Gold -> App / "platinum" serving layer)
--
-- Run after scripts/load_analysis_results.py has loaded
--   APP.MARCH_2023_TESTS and APP.TEXT_PHRASE_TFIDF.
-- Every statement is CREATE OR REPLACE, so the whole file can be re-run.
--
-- Why this layer exists: the dashboard and Claude must not scan the
-- 502M-row fact table on every click. FACT_REVIEWS is scanned once here,
-- and every serving table below is small (thousands of rows).
-- =====================================================================
USE ROLE APP_BUILDER;
USE WAREHOUSE TEAM_WH;
USE SCHEMA AMAZON_REVIEWS.APP;

-- ---------------------------------------------------------------------
-- 1. Category x month x purchase status: the single scan of FACT_REVIEWS
--    Star join: FACT_REVIEWS -> DIM_DATE (month) and DIM_CATEGORY (name)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE CATEGORY_MONTH_STATUS AS
SELECT
    c.category,
    c.category_name,
    d.month_start,
    CASE
        WHEN f.verified_purchase = TRUE  THEN 'Verified'
        WHEN f.verified_purchase = FALSE THEN 'Unverified'
        ELSE 'Unknown'
    END                                  AS purchase_status,
    COUNT(*)                             AS review_count,
    SUM(f.rating)                        AS rating_sum,
    COUNT_IF(f.is_low)                   AS low_rating_count,
    COUNT_IF(f.rating = 1)               AS star_1,
    COUNT_IF(f.rating = 2)               AS star_2,
    COUNT_IF(f.rating = 3)               AS star_3,
    COUNT_IF(f.rating = 4)               AS star_4,
    COUNT_IF(f.rating = 5)               AS star_5
FROM AMAZON_REVIEWS.GOLD.FACT_REVIEWS  f
JOIN AMAZON_REVIEWS.GOLD.DIM_DATE      d ON f.date_key     = d.date_key
JOIN AMAZON_REVIEWS.GOLD.DIM_CATEGORY  c ON f.category_key = c.category_key
GROUP BY 1, 2, 3, 4;

-- ---------------------------------------------------------------------
-- 2. Category x month (trend page)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE CATEGORY_MONTH AS
SELECT
    category,
    month_start,
    SUM(review_count)                                        AS review_count,
    SUM(rating_sum)                                          AS rating_sum,
    SUM(low_rating_count)                                    AS low_rating_count,
    ROUND(SUM(rating_sum) / SUM(review_count), 3)            AS avg_rating,
    ROUND(100.0 * SUM(low_rating_count) / SUM(review_count), 2) AS low_rating_pct
FROM CATEGORY_MONTH_STATUS
GROUP BY 1, 2;

-- ---------------------------------------------------------------------
-- 3. Category summary (category page)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE CATEGORY_SUMMARY AS
SELECT
    category,
    SUM(review_count)                                        AS review_count,
    SUM(star_1) AS star_1, SUM(star_2) AS star_2, SUM(star_3) AS star_3,
    SUM(star_4) AS star_4, SUM(star_5) AS star_5,
    ROUND(SUM(rating_sum) / SUM(review_count), 3)            AS avg_rating,
    ROUND(100.0 * SUM(low_rating_count) / SUM(review_count), 2) AS low_rating_pct
FROM CATEGORY_MONTH_STATUS
GROUP BY 1;

-- ---------------------------------------------------------------------
-- 4. Verified vs unverified, analysis window Apr 2022 - Mar 2023
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE VERIFIED_SUMMARY AS
SELECT
    category,
    purchase_status,
    SUM(review_count)                                        AS review_count,
    SUM(rating_sum)                                          AS rating_sum,
    SUM(low_rating_count)                                    AS low_rating_count,
    ROUND(SUM(rating_sum) / SUM(review_count), 3)            AS avg_rating,
    ROUND(100.0 * SUM(low_rating_count) / SUM(review_count), 2) AS low_rating_pct
FROM CATEGORY_MONTH_STATUS
WHERE month_start >= '2022-04-01'::DATE
  AND month_start <  '2023-04-01'::DATE
GROUP BY 1, 2;

-- ---------------------------------------------------------------------
-- 5. Product metadata quality (current SCD2 version)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE PRODUCT_QUALITY AS
SELECT
    category,
    COUNT(*)                                                 AS product_count,
    COUNT_IF(title IS NULL OR TRIM(title) = '')              AS missing_title_count,
    COUNT_IF(store IS NULL OR TRIM(store) = '')              AS missing_store_count,
    COUNT_IF(price IS NULL)                                  AS missing_price_count,
    ROUND(100.0 * missing_title_count / COUNT(*), 2)         AS missing_title_pct,
    ROUND(100.0 * missing_store_count / COUNT(*), 2)         AS missing_store_pct,
    ROUND(100.0 * missing_price_count / COUNT(*), 2)         AS missing_price_pct,
    COUNT_IF(price <= 0)                                     AS nonpositive_price_count,
    MIN(price)                                               AS min_price,
    MAX(price)                                               AS max_price
FROM AMAZON_REVIEWS.GOLD.DIM_PRODUCT
WHERE is_current = TRUE
GROUP BY 1;

-- ---------------------------------------------------------------------
-- 6. Watchlist products: every product with an eligible Feb-Mar 2023
--    comparison (9,993 rows), with its current product attributes
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE WATCHLIST_PRODUCTS AS
SELECT
    t.category,
    t.parent_asin,
    p.product_sk,
    COALESCE(NULLIF(TRIM(p.title), ''), t.parent_asin)       AS product_title,
    NULLIF(TRIM(p.store), '')                                AS store,
    p.price,
    p.average_rating                                         AS listing_avg_rating,
    p.rating_number                                          AS listing_rating_count,
    t.passes_bh_005                                          AS is_significant
FROM MARCH_2023_TESTS t
LEFT JOIN AMAZON_REVIEWS.GOLD.DIM_PRODUCT p
       ON p.category    = t.category
      AND p.parent_asin = t.parent_asin
      AND p.is_current  = TRUE;

-- ---------------------------------------------------------------------
-- 7. Monthly history for watchlist products, Jan 2022 - Aug 2023
--    (drill-down chart; window functions already computed in GOLD)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE WATCHLIST_PRODUCT_MONTH AS
SELECT
    m.category,
    m.parent_asin,
    m.month_start,
    m.n_reviews,
    m.n_low,
    m.low_share,
    m.prev_n_reviews,
    m.prev_n_low,
    m.low_share_change,
    m.is_eligible,
    m.is_rising,
    m.z_score
FROM AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH m
JOIN WATCHLIST_PRODUCTS w
  ON m.category    = w.category
 AND m.parent_asin = w.parent_asin
WHERE m.month_start >= '2022-01-01'::DATE
  AND m.month_start <  '2023-09-01'::DATE;

-- ---------------------------------------------------------------------
-- 8. Review samples for the 16 significant products (Feb-Mar 2023)
--    Low ratings first, at most 50 per product, text cut to 800 chars.
--    Only this table exposes review text, and only for 16 products.
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE WATCHLIST_REVIEW_SAMPLES AS
SELECT
    r.review_id,
    r.category,
    r.parent_asin,
    r.review_date,
    r.rating,
    r.verified_purchase,
    r.title                    AS review_title,
    LEFT(r.text, 800)          AS review_text
FROM AMAZON_REVIEWS.SILVER.SILVER_REVIEWS r
JOIN WATCHLIST_PRODUCTS w
  ON r.category    = w.category
 AND r.parent_asin = w.parent_asin
 AND w.is_significant = TRUE
WHERE r.review_date >= '2023-02-01'::DATE
  AND r.review_date <  '2023-04-01'::DATE
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY r.category, r.parent_asin
    ORDER BY IFF(r.rating <= 2, 0, 1), r.review_date DESC, r.review_id
) <= 50;

-- ---------------------------------------------------------------------
-- 9. Descriptive lists (same SQL as the analysis notebook, not BH-adjusted)
-- ---------------------------------------------------------------------
CREATE OR REPLACE TABLE RISING_TOP50_2023_03 AS
SELECT
    m.category,
    m.parent_asin,
    COALESCE(NULLIF(TRIM(p.title), ''), m.parent_asin)       AS product_title,
    p.store,
    m.month_start,
    m.prev_n_reviews,
    m.prev_n_low,
    m.n_reviews,
    m.n_low,
    ROUND(100.0 * m.prev_low_share, 2)                       AS previous_low_pct,
    ROUND(100.0 * m.low_share, 2)                            AS current_low_pct,
    ROUND(100.0 * m.low_share_change, 2)                     AS increase_pp,
    ROUND(m.z_score, 3)                                      AS z_score
FROM AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH m
LEFT JOIN AMAZON_REVIEWS.GOLD.DIM_PRODUCT p ON m.product_sk = p.product_sk
WHERE m.month_start = '2023-03-01'::DATE
  AND m.is_eligible = TRUE
  AND m.is_rising   = TRUE
ORDER BY m.low_share_change DESC, m.n_reviews DESC, m.category, m.parent_asin
LIMIT 50;

CREATE OR REPLACE TABLE CONSECUTIVE_RISING_TOP20 AS
SELECT
    cur.category,
    cur.parent_asin,
    cur.month_start,
    prev.prev_n_reviews                                      AS jan_reviews,
    prev.n_reviews                                           AS feb_reviews,
    cur.n_reviews                                            AS mar_reviews,
    ROUND(100.0 * prev.prev_low_share, 2)                    AS jan_low_pct,
    ROUND(100.0 * prev.low_share, 2)                         AS feb_low_pct,
    ROUND(100.0 * cur.low_share, 2)                          AS mar_low_pct,
    ROUND(100.0 * (cur.low_share - prev.prev_low_share), 2)  AS jan_to_mar_increase_pp
FROM AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH cur
JOIN AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH prev
  ON cur.category    = prev.category
 AND cur.parent_asin = prev.parent_asin
 AND prev.month_start = DATEADD('MONTH', -1, cur.month_start)
WHERE cur.month_start = '2023-03-01'::DATE
  AND cur.is_eligible = TRUE AND prev.is_eligible = TRUE
  AND cur.is_rising   = TRUE AND prev.is_rising   = TRUE
ORDER BY jan_to_mar_increase_pp DESC, mar_reviews DESC, cur.category, cur.parent_asin
LIMIT 20;

-- ---------------------------------------------------------------------
-- 10. Early-warning view used by the dashboard and Claude
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW EARLY_WARNING AS
SELECT
    t.category,
    t.parent_asin,
    w.product_title,
    w.store,
    t.prev_n_reviews,
    t.prev_n_low,
    ROUND(100.0 * t.prev_n_low / t.prev_n_reviews, 2)        AS prev_low_pct,
    t.n_reviews,
    t.n_low,
    ROUND(100.0 * t.n_low / t.n_reviews, 2)                  AS low_pct,
    ROUND(t.increase_pp, 2)                                  AS increase_pp,
    t.z_score,
    t.p_value,
    t.q_value_bh,
    t.passes_bh_005                                          AS is_significant
FROM MARCH_2023_TESTS t
LEFT JOIN WATCHLIST_PRODUCTS w
  ON w.category = t.category AND w.parent_asin = t.parent_asin;

-- Quick look
SELECT table_name, row_count, ROUND(bytes / 1e6, 1) AS mb
FROM AMAZON_REVIEWS.INFORMATION_SCHEMA.TABLES
WHERE table_schema = 'APP'
ORDER BY table_name;
