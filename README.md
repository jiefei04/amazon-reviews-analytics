# Amazon Reviews Early Warning

**ADSP 31011 Cloud-Native Data Engineering · Autumn 2026 · Final Project**
Yuki Wang · Gloria Zhong · Xintong Hu · Jiefei Lan

**Live dashboard:** https://amazon-reviews-early-warning.streamlit.app

## The problem

Brand and product managers on Amazon see an average star rating, and averages hide trouble. A product can sit at 4.2 stars while its latest reviews turn sharply negative. With hundreds of millions of reviews, nobody can read them all.

**Question:** which products have a rising share of 1 to 2 star reviews, and which of them should a seller investigate first?

**Audience:** brand managers, product managers and marketplace seller teams.

**What a good answer changes:** instead of reacting to complaints one by one, a team gets a short monthly list of products whose low-rating share jumped by more than chance would explain, with the reviews that explain why.

## Answer in one paragraph

In March 2023, 9,993 products had at least 30 reviews in both February and March. 4,776 of them showed a higher low-rating share, which is far too many to investigate. After a one-sided Fisher exact test with Benjamini–Hochberg correction, **16 products** remain. The clearest is a pair of Flamingals jeans that went from 51% low ratings (18 of 35) to 97% (208 of 214), with reviews about listing photos that did not match, sizing, stretch and returns. Slow, multi-month rises are not caught by a one-month test: a power bank climbed from 7% low ratings in January to 48% in February and 54% in March, but its February to March step did not pass, so it belongs on a watch list. Category baselines range from 6.1% (Kindle Store) to 25.1% (Subscription Boxes), so products should be compared with their own category.

## Does the warning hold up across months?

March 2023 was our demo month, so we re-ran the same rule on every month from April 2022 to March 2023 with `scripts/backtest_warning.py`: at least 30 reviews in the month and the month before, a one-sided Fisher exact test on each comparison, and Benjamini–Hochberg correction within the month. The script reproduces the March 2023 analysis exactly (9,993 comparisons, 16 flags). Then we looked at the month after each flag, counting only products with at least 30 reviews in that next month. That leaves 134 of the 157 flags. The 23 left out include 8 of the 16 March 2023 flags, because April 2023 has far fewer reviews.

| Test month | Eligible | Rising | Flagged | Flagged, next month above pre-flag level | Rising but not flagged, next month above pre-flag level |
|---|---|---|---|---|---|
| Apr 2022 | 9,636 | 4,666 | 4 | 3 of 3 | 68.8% |
| May 2022 | 9,800 | 5,052 | 12 | 9 of 9 | 70.1% |
| Jun 2022 | 10,144 | 5,108 | 3 | 3 of 3 | 68.7% |
| Jul 2022 | 11,491 | 5,774 | 7 | 7 of 7 | 68.8% |
| Aug 2022 | 13,207 | 6,561 | 9 | 8 of 8 | 68.4% |
| Sep 2022 | 11,375 | 5,794 | 7 | 7 of 7 | 67.2% |
| Oct 2022 | 9,937 | 4,924 | 10 | 8 of 9 | 65.4% |
| Nov 2022 | 9,370 | 4,515 | 9 | 8 of 9 | 58.9% |
| Dec 2022 | 10,097 | 4,440 | 13 | 7 of 7 | 62.8% |
| Jan 2023 | 12,509 | 5,850 | 16 | 14 of 16 | 79.0% |
| Feb 2023 | 10,444 | 6,537 | 51 | 47 of 48 | 73.9% |
| Mar 2023 | 9,993 | 4,776 | 16 | 8 of 8 | 73.8% |
| **All 12 months** | **128,003** | **63,997** | **157** | **129 of 134 (96.3%)** | **68.9%** |

What this shows:

* The rule is selective in every month. Roughly half of eligible products rise each month (4,440 to 6,561), and the test keeps 3 to 51 of them, 157 in total.
* Flags tend to persist. 96.3% of flagged products were still above their pre-flag low-rating share a month later, against 68.9% of products that rose without being flagged. Part of this gap comes from jump size: flagged products rose by about 25 percentage points on average, and smaller rises fall back more easily.
* Flags do not predict a further climb. 38.1% of flagged products had a next-month low-rating share at least as high as in the flag month, about the same as the 37.3% of unflagged risers. A flag points to a product that has moved to a higher level, so the seller should look at it rather than wait for it to fade.
* February 2023 stands out with 51 flags, more than three times any other month. We have not explained this spike yet, so it deserves a closer look before its flags are read as a real wave of problems.

Results: `data/local/backtest_monthly.csv` (one row per month) and `data/local/backtest_flags.csv` (all 157 flagged product-months).

## EDA highlights

Full results, charts and checks: [`docs/05_eda_validation.pdf`](docs/05_eda_validation.pdf) (rendered copy of `notebooks/05_eda_validation.ipynb`).

| What we profiled | Finding | What we did about it |
|---|---|---|
| Shape | 502,432,666 cleaned reviews, 35,003,183 products, 33 categories, reviews from 17 Jun 1996 to 14 Sep 2023 | all 33 categories kept, Unknown excluded |
| Rating distribution | J-shaped: 65.5% five stars, 12.6% four, 7.0% three, 4.9% two, 10.0% one. 14.91% of reviews are low (1 to 2 stars) | low-rating share as the signal, because the average hides the one-star tail |
| Category differences | low-rating share from 6.06% (Kindle Store) to 25.07% (Subscription Boxes). Categories range from 16K to 67M reviews | products judged against their own category and history |
| Volume over time | monthly reviews fall from 5.6M in March 2023 to 0.7M in August, and September is partial | March 2023 as the demo month, thin months not compared |
| Missing values | 58.20% of products have no price, 2.73% no store, 0.90% no title | price kept out of the warning rule |
| Outliers | 806,319 products (2.30%) have a zero or negative price. The highest price, 1,099,995, is a real collectible coin. The 20 highest prices match between Silver and Gold, and four extremes were traced back to Bronze | flagged and kept, not used in the rule |
| Review text (Cell Phones and Accessories, Apr 2022 to Mar 2023, 3,000 low vs 3,000 high ratings) | "not work" appears in 7.5% of low-rating and 0.9% of high-rating reviews. Low ratings also mention fit and charging | text read next to each flag, not used as proof of cause |
| Verified purchases (all 33 categories, Apr 2022 to Mar 2023) | low-rating share 19.9% for verified vs 10.9% for unverified, same direction in 26 of 33 categories | reported as an association only |
| Surprise | a jump in low ratings on few reviews looks dramatic but is often noise: 4,776 products rose, only 16 passed the test | Fisher exact test with Benjamini–Hochberg correction and a 30-review minimum |

## Data sources

| Source | What | Size | How obtained |
|---|---|---|---|
| Amazon Reviews 2023, reviews | ratings, text, timestamps, helpful votes, verified flag | 507,730,787 rows in 33 category files, Jun 1996 to Sep 2023 | JSONL.gz from the McAuley Lab public file server, streamed into Cloud Storage from Google Cloud Shell (`ingestion/`) |
| Amazon Reviews 2023, item metadata | title, store, price, categories, details | 35,003,183 products in 33 files | same |

66 files, 542,733,970 raw JSON rows, 86.6 GB in Snowflake Bronze. This is larger than any team laptop's memory, so every step after download runs in the cloud. The data is released for research. The separate Unknown category file is excluded. We use it for noncommercial coursework, cite it, and do not redistribute raw reviews. This repo contains only aggregate exports and code.

Challenges and how we handled them: nested JSON (VARIANT columns, flattened in Silver), no review ID in the source (SHA-256 of the full record), 5,298,108 exact duplicates and 13 invalid ratings (removed and counted), category sizes from 16K to 67M reviews (minimum-review thresholds and per-category baselines), 58% of products without a price (price kept out of the warning rule), metadata that is a single snapshot (SCD2 implemented, change history demonstrated with labeled simulated changes), and a sharp drop in review volume after April 2023 (March 2023 used as the demonstration month, September 2023 excluded as partial).

## Architecture

```mermaid
flowchart LR
    HF[McAuley Lab file server<br/>Amazon Reviews 2023<br/>66 JSONL.gz files] -->|Cloud Shell, Storage Transfer| GCS[(Google Cloud Storage<br/>raw landing)]
    GCS --> DBX[Databricks PySpark<br/>profiling all 33 categories]
    GCS -->|external stage| B
    subgraph SF[Snowflake · AMAZON_REVIEWS]
        B[BRONZE<br/>raw JSON, 66 views] --> S[SILVER<br/>typed, deduplicated]
        S --> G[GOLD<br/>star schema + SCD2<br/>FACT_PRODUCT_MONTH]
        G --> A[APP<br/>small serving tables<br/>+ reconciliation]
    end
    NB[Analysis notebook<br/>Fisher + BH, TF-IDF] -->|results| A
    G --> NB
    A -->|APP_SVC key pair,<br/>read-only role| ST[Streamlit dashboard<br/>Streamlit Community Cloud]
    A -->|APP_SVC key pair,<br/>read-only role| MCP[MCP server<br/>6 read-only tools] --> CL[Claude Desktop]
```

| Tool | Job | Why this tool |
|---|---|---|
| Google Cloud Storage | landing zone for the 66 raw files, loaded with a Cloud Shell script and Storage Transfer Service | 87.77 GiB of compressed files never touch a laptop, and both Databricks and Snowflake read them in place |
| Databricks (PySpark) | profiling and data-quality counts across all 33 categories, cross-check of Silver | Spark scans all 66 files in parallel straight from Cloud Storage before anything is loaded |
| Snowflake | Bronze, Silver, Gold warehouse and the APP serving layer | VARIANT columns hold the nested JSON as loaded, SQL handles 502M rows with a resource monitor capping credits, and a zero-copy clone lets us demonstrate SCD2 safely |
| Streamlit (Community Cloud) | public dashboard for managers, reading the APP schema with a read-only key-pair user | deploys straight from this repo, keeps the key in its Secrets, and needs no server to manage |
| Claude with an MCP server | natural-language exploration through predefined, read-only tools | managers can ask questions in plain English, while the tools limit Claude to small read-only queries |

**Design choice: direct file-to-warehouse loading.** The course pattern runs from an operational store (Cloud SQL) to the warehouse. Our source is a static historical file release, so we load it directly from Cloud Storage into Snowflake instead of adding a separate Cloud SQL store, a change from our proposal. Bronze preserves the source records, Silver cleans the data and separates reviews and products, and Gold provides the dimensional model. This keeps the batch pipeline simple, and it means the project does not demonstrate a separate OLTP-to-OLAP migration.

### Layers

| Layer | Schema | What happens | Rows |
|---|---|---|---|
| Bronze | `RAW`, `BRONZE` | raw JSON loaded as is, one view per file | 542,733,970 (507,730,787 reviews + 35,003,183 product records) |
| Silver | `SILVER` | ratings 1 to 5 only, SHA-256 review ID, exact duplicates removed, timestamps to UTC dates, prices parsed | 502,432,666 reviews · 35,003,183 products |
| Gold | `GOLD` | star schema, SCD2 product dimension, product × month metric table | 502,432,666 facts · 186,146,784 product-months |
| App | `APP` | small aggregates the dashboard and Claude read, reconciled against Gold | thousands of rows each |

### Data model (Gold)

* `FACT_REVIEWS`: one row per deduplicated review. Keys to `DIM_PRODUCT` (`product_sk`), `DIM_CATEGORY` (`category_key`), `DIM_DATE` (`date_key`). Measures: `rating`, `is_low`, `helpful_vote`, `verified_purchase`.
* `DIM_PRODUCT`: SCD2 on title, store, main category, price, average rating and rating count (`valid_from`, `valid_to`, `is_current`, `row_hash`). Loaded by the `APPLY_PRODUCT_SCD2` procedure, which is idempotent.
* `DIM_CATEGORY`, `DIM_DATE`: 33 categories and 9,951 days.
* `FACT_PRODUCT_MONTH`: one row per product and month with reviews. Low-rating share, previous month via window functions, change, eligibility, rising flag and a two-proportion z score.

### Definitions

* Low rating: 1 or 2 stars.
* Eligible comparison: the product has at least 30 reviews in the month and in the previous calendar month.
* Rising: eligible and the low-rating share went up.
* Significant: one-sided Fisher exact test, Benjamini–Hochberg q ≤ 0.05 across all 9,993 eligible February to March 2023 comparisons.

## Proving the numbers

* Bronze: 66 of 66 files loaded with 0 parse errors, row counts match the Databricks profile of the same files.
* Silver: 507,730,787 − 5,298,108 duplicates − 13 invalid = 502,432,666. 0 reviews without a product.
* Gold: 7 of 7 checks pass (fact = Silver, no missing keys, monthly table = fact, one current version per product).
* App: `sql/app/03_reconciliation.sql` checks every serving table against Gold and stores the result in `APP.RECONCILIATION`, which the dashboard shows.
* Cases: Flamingals and the power bank were recomputed from Silver review rows and match Gold.

Where to see each check: the Snowflake notebooks are committed without cell outputs, so the checks are written as SQL that anyone can re-run. Bronze file and parse-error counts are step 6 of `02_bronze_load`, the Silver and Databricks cross-check is step 6 of `03_silver_clean`, the 7 Gold checks are step 14 of `04_gold_model`, and the 12 App checks are `sql/app/03_reconciliation.sql`, also shown live on the dashboard page *Data quality and reconciliation*. Silver vs Gold totals, with their outputs, are in `docs/05_eda_validation.pdf`. The Databricks notebook keeps its outputs.

## Queries

Analysis queries are in `sql/analysis/` (taken from the notebook) and the serving layer is in `sql/app/`:

| File | Question it answers | Joins | Window and grouping | Aggregates |
|---|---|---|---|---|
| `01_category_rating_distribution.sql` | how ratings spread in each category, over all 502M reviews | none, `FACT_REVIEWS` only | `GROUP BY category` | `COUNT`, `COUNT_IF` per star, low-rating share |
| `02_category_monthly_trend.sql` | category volume and low-rating share by month | none | `DATE_TRUNC('MONTH')`, `GROUP BY` category and month | `COUNT`, `COUNT_IF(is_low)` |
| `03_product_metadata_quality.sql` | missing fields and price outliers | none, current SCD2 rows of `DIM_PRODUCT` | `GROUP BY category` | `COUNT_IF` for missing title, store, price and non-positive price, `MIN` and `MAX` price |
| `04_march_2023_rising_with_product.sql` | which products rose in March 2023, with their names | `FACT_PRODUCT_MONTH` to `DIM_PRODUCT` on `product_sk` | filter to March 2023 | share change and z-score from Gold |
| `05_consecutive_rising_self_join.sql` | which products rose two months in a row | self-join of `FACT_PRODUCT_MONTH` to the previous month | `DATEADD('MONTH', -1)` | January, February and March shares |
| `06_threshold_sensitivity.sql` | how the list shrinks as the review minimum rises: 19,567 / 9,993 / 4,100 / 1,038 eligible at 20 / 30 / 50 / 100 (output in `docs/05_eda_validation.pdf`) | `FACT_PRODUCT_MONTH` to a threshold list | `GROUP BY` threshold | `COUNT_IF` eligible and rising |
| `07_verified_vs_unverified.sql` | low-rating share for verified and unverified buyers | none | April 2022 to March 2023, `GROUP BY` category and status | `COUNT`, `COUNT_IF`, `AVG(rating)` |
| `08_text_sample_hash_qualify.sql` | a reproducible balanced sample of review text | none | `QUALIFY ROW_NUMBER() OVER (PARTITION BY rating_group ORDER BY HASH(review_id, 2026))` | 3,000 rows per group |
| `09_silver_gold_reconciliation.sql` | do Silver and Gold hold the same reviews | `UNION ALL` of the two layers | whole tables | `COUNT`, `SUM(rating)`, `COUNT_IF(is_low)`, min and max date |
| `10_case_check_from_silver.sql` | does the jeans case hold when recomputed from review rows | none, Silver only | February vs March 2023, `GROUP BY` ASIN variant | `COUNT_IF` by month |
| `11_scd2_point_in_time_join.sql` | which product version was valid when each review was written | `FACT_REVIEWS` to the SCD2 dimension on `valid_from` / `valid_to` | ordered by review time | none |
| `sql/app/02_build_app_schema.sql` | all serving tables, from one scan of the fact table | star join `FACT_REVIEWS` to `DIM_DATE` and `DIM_CATEGORY`, watchlist to `DIM_PRODUCT` | `GROUP BY` category and month, `QUALIFY ROW_NUMBER()` for review samples | `COUNT`, `COUNT_IF`, shares |

Performance: the 502M-row fact table is scanned once to build `APP.CATEGORY_MONTH_STATUS`. Every dashboard and Claude request then reads tables of a few thousand rows on an X-Small warehouse with a credit cap, so a click costs almost nothing.

## How to run

**0. Land and profile the raw data**

1. In Google Cloud Shell: `cd ingestion && python cloud_ingest_all.py --bucket <your-bucket>` prints the plan, and `--execute` streams each file from the McAuley Lab server into `gs://<bucket>/raw/<category>/` with its source URL and SHA-256 in the object metadata. Nothing is copied to a laptop. The remaining 25 categories were moved with Google Storage Transfer Service from the URL list `storage_transfer_remaining_25_categories.tsv`.
2. In Databricks: store a short-lived GCS read token in the secret scope `amazon-reviews-gcs`, then `notebooks/00_databricks_profiling.ipynb` profiles all 33 categories with PySpark straight from Cloud Storage (507,730,787 review rows, 35,003,183 product rows, 0 parse errors).

**1. Pipeline** (Snowflake notebooks, run in order, all re-runnable): `notebooks/01_connect_gcs`, `02_bronze_load`, `02b_bronze_views`, `03_silver_clean`, `04_gold_model`. Then the analysis notebook `notebooks/05_eda_validation.ipynb`. The twelve-month back-test is `scripts/backtest_warning.py`, which reads `GOLD.FACT_PRODUCT_MONTH` with the read-only role and writes two CSVs to `data/local/`. It takes Snowflake credentials from the environment variables in `.env.example`, and falls back to the Claude Desktop MCP config only if they are not set. A rendered copy with every chart and result is in [`docs/05_eda_validation.pdf`](docs/05_eda_validation.pdf), which opens directly on GitHub.

**Access setup.** Notebooks 01 to 04 run as `ACCOUNTADMIN` on `COMPUTE_WH`. After 04, run `sql/setup/00_team_access.sql` once, which creates `TEAM_WH`, the read-only `TEAM_READER` role and its grants on Silver and Gold. Notebook 05 and the serving layer then run on `TEAM_WH`.

**2. Serving layer** (Snowsight, all files re-runnable)

1. `sql/app/00_admin_setup.sql` once, as ACCOUNTADMIN. Generate the key pair first with `./scripts/make_keypair.sh` and paste the public key into the file.
2. `sql/app/01_create_result_tables.sql`, then load `data/local/march_2023_statistical_tests.csv` and `data/local/text_phrase_tfidf.csv` into those tables with Snowsight Load Data (or `scripts/load_analysis_results.py`). Expect 9,993 tests with 16 significant, and 2,818 phrases.
3. `sql/app/02_build_app_schema.sql`, then `sql/app/03_reconciliation.sql`. All 12 checks should pass.

**3. Dashboard**

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
DATA_BACKEND=local streamlit run app/streamlit_app.py            # offline, aggregate CSVs in data/local
cp .env.example .env                                             # fill in, never commit
set -a; source .env; set +a; streamlit run app/streamlit_app.py  # live on Snowflake
```

Deployed on Streamlit Community Cloud from this repo (`app/streamlit_app.py`, Python 3.13). The Snowflake settings and the private key are stored in the app's Secrets, never in the repo.

**4. Claude over MCP**

Add the server to Claude Desktop (`~/Library/Application Support/Claude/claude_desktop_config.json`, template in `docs/claude_desktop_config.example.json`), restart Claude, and ask for example: "Which products should a seller investigate first in March 2023, and what are customers complaining about for the top one?"

Tools: `get_overview`, `list_early_warning`, `get_product_detail`, `compare_categories`, `get_monthly_trend`, `get_review_phrases`. Each is a predefined query on the APP schema, run as `APP_SVC` with the read-only `TEAM_READER` role. The role means Claude cannot change data, and because the six tools only query small APP tables and accept no free SQL, Claude never scans the 502M-row fact table.

No keys, passwords or connection strings are stored in this repo.

## Limitations

Reviews are observational and self-selected, so findings are associations, not causes, and do not represent all customers. A flag is a lead for investigation, not a confirmed defect. Review volume is not sales. Prices and titles come from one metadata snapshot. Some reviews were edited after posting. Fisher tests assume independent reviews, and dependence can affect false-discovery control. Text phrase shares use 3,000 sampled reviews per group and are not complaint prevalence. The twelve-month back-test only follows flags whose next month has at least 30 reviews (134 of 157). Products whose reviews dropped after a flag, because the problem faded or sales fell, are left out, so the 96.3% persistence figure may be optimistic.

## Team

| Member | Owned |
|---|---|
| Yuki Wang | ingestion to Cloud Storage (`ingestion/`), PySpark profiling in Databricks (`notebooks/00_databricks_profiling.ipynb`) |
| Gloria Zhong | Snowflake Bronze, Silver and Gold, SCD2, reconciliation |
| Xintong Hu | EDA, statistical testing, text analysis, case validation |
| Jiefei Lan | APP serving layer, Streamlit dashboard and Streamlit Cloud deployment, MCP server, repo |

Jiefei maintained the repo as integrator, so some teammates' notebooks and scripts were committed from her account. The table above shows who built each part.

## Source

McAuley Lab, Amazon Reviews 2023. https://amazon-reviews-2023.github.io/ · https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023
