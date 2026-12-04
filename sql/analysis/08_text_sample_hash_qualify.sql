-- Reproducible balanced text sample: hash sampling + QUALIFY ROW_NUMBER window
-- Source: notebooks/04_Full_Category_EDA_Validation.ipynb (dataframe_24)

WITH sampled AS (
    SELECT
        review_id,
        review_date,
        rating,
        text AS review_text,
        CASE
            WHEN rating IN (1, 2) THEN 'Low'
            WHEN rating IN (4, 5) THEN 'High'
        END AS rating_group
    FROM amazon_reviews.silver.silver_reviews
    WHERE category = 'Cell_Phones_and_Accessories'
      AND review_date >= '2022-04-01'::DATE
      AND review_date < '2023-04-01'::DATE
      AND rating IN (1, 2, 4, 5)
      AND text IS NOT NULL
      AND LENGTH(TRIM(text)) >= 30
      AND MOD(
          MOD(HASH(review_id, 2026), 1000) + 1000,
          1000
      ) < 20
)
SELECT *
FROM sampled
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY rating_group
    ORDER BY HASH(review_id, 42), review_id
) <= 3000
ORDER BY rating_group, review_id;
