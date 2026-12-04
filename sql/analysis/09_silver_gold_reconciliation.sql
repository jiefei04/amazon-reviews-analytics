-- Silver vs Gold reconciliation: counts, rating sums, low counts, date range
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_8)

SELECT
    'SILVER' AS data_layer,
    COUNT(*) AS review_count,
    SUM(rating) AS rating_sum,
    COUNT_IF(rating IN (1, 2)) AS low_rating_count,
    MIN(review_date) AS first_review_date,
    MAX(review_date) AS last_review_date
FROM amazon_reviews.silver.silver_reviews

UNION ALL

SELECT
    'GOLD' AS data_layer,
    COUNT(*) AS review_count,
    SUM(rating) AS rating_sum,
    COUNT_IF(is_low) AS low_rating_count,
    MIN(review_date) AS first_review_date,
    MAX(review_date) AS last_review_date
FROM amazon_reviews.gold.fact_reviews;
