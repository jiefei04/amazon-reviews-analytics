-- Products rising two months in a row: self-join on FACT_PRODUCT_MONTH with DATEADD
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_20)

SELECT
    cur.category,
    cur.parent_asin,
    cur.month_start,
    prev.prev_n_reviews AS jan_reviews,
    prev.n_reviews AS feb_reviews,
    cur.n_reviews AS mar_reviews,
    ROUND(100.0 * prev.prev_low_share, 2) AS jan_low_pct,
    ROUND(100.0 * prev.low_share, 2) AS feb_low_pct,
    ROUND(100.0 * cur.low_share, 2) AS mar_low_pct,
    ROUND(
        100.0 * (cur.low_share - prev.prev_low_share), 2
    ) AS jan_to_mar_increase_pp
FROM amazon_reviews.gold.fact_product_month cur
JOIN amazon_reviews.gold.fact_product_month prev
    ON cur.category = prev.category
   AND cur.parent_asin = prev.parent_asin
   AND prev.month_start = DATEADD('MONTH', -1, cur.month_start)
WHERE cur.month_start = '2023-03-01'::DATE
  AND cur.is_eligible = TRUE
  AND prev.is_eligible = TRUE
  AND cur.is_rising = TRUE
  AND prev.is_rising = TRUE
ORDER BY
    jan_to_mar_increase_pp DESC,
    mar_reviews DESC,
    cur.category,
    cur.parent_asin
LIMIT 20;
