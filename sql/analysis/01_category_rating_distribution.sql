-- Rating distribution and low-rating share by category (aggregation over 502M-row fact)
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_9)

SELECT
    category,
    COUNT(*) AS review_count,
    COUNT_IF(rating = 1) AS star_1,
    COUNT_IF(rating = 2) AS star_2,
    COUNT_IF(rating = 3) AS star_3,
    COUNT_IF(rating = 4) AS star_4,
    COUNT_IF(rating = 5) AS star_5,
    ROUND(AVG(rating), 3) AS avg_rating,
    ROUND(
        100.0 * COUNT_IF(is_low) / COUNT(*),
        2
    ) AS low_rating_pct
FROM amazon_reviews.gold.fact_reviews
GROUP BY category
ORDER BY review_count DESC;
