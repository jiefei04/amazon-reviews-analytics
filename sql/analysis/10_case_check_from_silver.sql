-- Case validation: recompute Flamingals Feb/Mar counts by variant from Silver
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_18)

SELECT
    asin,
    COUNT_IF(review_date < '2023-03-01'::DATE)
        AS feb_reviews,
    COUNT_IF(
        review_date < '2023-03-01'::DATE
        AND rating IN (1, 2)
    ) AS feb_low,
    COUNT_IF(review_date >= '2023-03-01'::DATE)
        AS mar_reviews,
    COUNT_IF(
        review_date >= '2023-03-01'::DATE
        AND rating IN (1, 2)
    ) AS mar_low,
    ROUND(
        100.0 * feb_low / NULLIF(feb_reviews, 0), 2
    ) AS feb_low_pct,
    ROUND(
        100.0 * mar_low / NULLIF(mar_reviews, 0), 2
    ) AS mar_low_pct
FROM amazon_reviews.silver.silver_reviews
WHERE category = 'Clothing_Shoes_and_Jewelry'
  AND parent_asin = 'B0BHVXWGFH'
  AND review_date >= '2023-02-01'::DATE
  AND review_date < '2023-04-01'::DATE
GROUP BY asin
ORDER BY mar_reviews DESC, asin;
