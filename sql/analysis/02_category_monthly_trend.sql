-- Category x month volume and low-rating share (time grain)
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_11)

SELECT
    category,
    DATE_TRUNC('MONTH', review_date)::DATE AS month_start,
    COUNT(*) AS review_count,
    SUM(rating) AS rating_sum,
    COUNT_IF(is_low) AS low_rating_count,
    ROUND(AVG(rating), 3) AS avg_rating,
    ROUND(
        100.0 * COUNT_IF(is_low) / COUNT(*),
        2
    ) AS low_rating_pct
FROM amazon_reviews.gold.fact_reviews
GROUP BY 1, 2
ORDER BY 1, 2;
