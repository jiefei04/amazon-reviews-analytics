-- Sensitivity of the warning list to the minimum-review threshold
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_19)

WITH thresholds AS (
    SELECT column1 AS min_reviews
    FROM VALUES (20), (30), (50), (100)
),
march AS (
    SELECT *
    FROM amazon_reviews.gold.fact_product_month
    WHERE month_start = '2023-03-01'::DATE
)
SELECT
    t.min_reviews,
    COUNT(*) AS eligible_comparisons,
    COUNT_IF(m.low_share_change > 0) AS rising_comparisons,
    COUNT_IF(
        m.category = 'Clothing_Shoes_and_Jewelry'
        AND m.parent_asin = 'B0BHVXWGFH'
    ) AS case_is_eligible
FROM march m
JOIN thresholds t
    ON m.n_reviews >= t.min_reviews
   AND m.prev_n_reviews >= t.min_reviews
GROUP BY t.min_reviews
ORDER BY t.min_reviews;
