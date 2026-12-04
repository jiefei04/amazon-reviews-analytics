-- Verified vs unverified low-rating share by category, Apr 2022 - Mar 2023
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_23)

SELECT
    category,
    CASE
        WHEN verified_purchase = TRUE THEN 'Verified'
        WHEN verified_purchase = FALSE THEN 'Unverified'
        ELSE 'Unknown'
    END AS purchase_status,
    COUNT(*) AS review_count,
    SUM(rating) AS rating_sum,
    COUNT_IF(is_low) AS low_rating_count,
    ROUND(AVG(rating), 3) AS avg_rating,
    ROUND(
        100.0 * COUNT_IF(is_low) / COUNT(*), 2
    ) AS low_rating_pct
FROM amazon_reviews.gold.fact_reviews
WHERE review_date >= '2022-04-01'::DATE
  AND review_date < '2023-04-01'::DATE
GROUP BY 1, 2
ORDER BY category, purchase_status;
