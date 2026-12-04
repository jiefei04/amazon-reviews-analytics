-- Missing title/store/price and price outliers on current SCD2 product versions
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_12)

SELECT
    category,
    COUNT(*) AS product_count,
    COUNT_IF(
        title IS NULL OR TRIM(title) = ''
    ) AS missing_title_count,
    COUNT_IF(
        store IS NULL OR TRIM(store) = ''
    ) AS missing_store_count,
    COUNT_IF(price IS NULL) AS missing_price_count,
    ROUND(
        100.0 * COUNT_IF(
            title IS NULL OR TRIM(title) = ''
        ) / COUNT(*), 2
    ) AS missing_title_pct,
    ROUND(
        100.0 * COUNT_IF(
            store IS NULL OR TRIM(store) = ''
        ) / COUNT(*), 2
    ) AS missing_store_pct,
    ROUND(
        100.0 * COUNT_IF(price IS NULL) / COUNT(*), 2
    ) AS missing_price_pct,
    COUNT_IF(price <= 0) AS nonpositive_price_count,
    MIN(price) AS min_price,
    MAX(price) AS max_price
FROM amazon_reviews.gold.dim_product
WHERE is_current = TRUE
GROUP BY category
ORDER BY product_count DESC;
