-- Point-in-time join on the SCD2 product dimension
-- Each review is matched to the product version that was valid when the review was written,
-- instead of the current version that FACT_REVIEWS stores.
-- Runs on the SCD2 demo table from notebooks/04_gold_model.ipynb (step 9), where three
-- Subscription_Boxes products have a simulated second version. All of their reviews predate
-- the simulated change, so each review matches the original version. A review written after
-- the change would match the new version.

WITH changed AS (
    SELECT DISTINCT category, parent_asin
    FROM amazon_reviews.gold.dim_product_scd2_demo
    WHERE record_source = 'SIMULATED_CHANGE'
)
SELECT
    f.review_id,
    f.parent_asin,
    f.review_ts,
    d.title,
    d.price,
    d.valid_from,
    d.valid_to,
    d.is_current
FROM amazon_reviews.gold.fact_reviews f
JOIN changed c
    ON c.category = f.category
   AND c.parent_asin = f.parent_asin
JOIN amazon_reviews.gold.dim_product_scd2_demo d
    ON d.category = f.category
   AND d.parent_asin = f.parent_asin
   AND f.review_ts >= d.valid_from
   AND f.review_ts < COALESCE(d.valid_to, '9999-12-31'::TIMESTAMP_NTZ)
ORDER BY f.parent_asin, f.review_ts;
