-- Rising products in March 2023 joined to DIM_PRODUCT (descriptive top 50)
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_14)

SELECT
    m.category,
    m.parent_asin,
    COALESCE(NULLIF(TRIM(p.title), ''), m.parent_asin)
        AS product_title,
    p.store,
    m.month_start,
    m.prev_n_reviews,
    m.prev_n_low,
    m.n_reviews,
    m.n_low,
    ROUND(100.0 * m.prev_low_share, 2)
        AS previous_low_pct,
    ROUND(100.0 * m.low_share, 2)
        AS current_low_pct,
    ROUND(100.0 * m.low_share_change, 2)
        AS increase_pp,
    ROUND(m.z_score, 3) AS z_score
FROM amazon_reviews.gold.fact_product_month m
LEFT JOIN amazon_reviews.gold.dim_product p
    ON m.product_sk = p.product_sk
WHERE m.month_start = '2023-03-01'::DATE
  AND m.is_eligible = TRUE
  AND m.is_rising = TRUE
ORDER BY
    m.low_share_change DESC,
    m.n_reviews DESC,
    m.category,
    m.parent_asin
LIMIT 50;
