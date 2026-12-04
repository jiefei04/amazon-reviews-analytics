# Amazon Reviews Early Warning

**ADSP 31011 Cloud-Native Data Engineering · Autumn 2026 · Final Project**
Yuki Wang · Gloria Zhong · Xintong Hu · Jiefei Lan

## The problem

Brand and product managers on Amazon see an average star rating, and averages hide trouble. A product can sit at 4.2 stars while its latest reviews turn sharply negative. With hundreds of millions of reviews, nobody can read them all.

**Question:** which products have a rising share of 1 to 2 star reviews, and which of them should a seller investigate first?

**Audience:** brand managers, product managers and marketplace seller teams.

**What a good answer changes:** instead of reacting to complaints one by one, a team gets a short monthly list of products whose low-rating share jumped by more than chance would explain, with the reviews that explain why.

## Answer in one paragraph

In March 2023, 9,993 products had at least 30 reviews in both February and March. 4,776 of them showed a higher low-rating share, which is far too many to investigate. After a one-sided Fisher exact test with Benjamini–Hochberg correction, **16 products** remain. The clearest is a pair of Flamingals jeans that went from 51% low ratings (18 of 35) to 97% (208 of 214), with reviews about listing photos that did not match, sizing, stretch and returns. Large jumps on small samples, such as a power bank that went from 7% to 54% between January and March, did not pass the test and belong on a watch list. Category baselines range from 6.1% (Kindle Store) to 25.1% (Subscription Boxes), so products should be compared with their own category.

## Data sources

| Source | What | Size | How obtained |
|---|---|---|---|
| Amazon Reviews 2023, reviews | ratings, text, timestamps, helpful votes, verified flag | 507,730,787 rows in 33 category files, Jun 1996 to Sep 2023 | JSONL.gz from the UCSD McAuley Lab release on Hugging Face, copied to Cloud Storage |
| Amazon Reviews 2023, item metadata | title, store, price, categories, details | 35,003,183 products in 33 files | same |

66 files, 542,733,970 raw JSON rows, 86.6 GB in Snowflake Bronze. This is larger than any team laptop's memory, so every step after download runs in the cloud. The data is released for research. We use it for noncommercial coursework, cite it, and do not redistribute raw reviews. This repo contains only aggregate exports and code.

Challenges and how we handled them: nested JSON (VARIANT columns, flattened in Silver), no review ID in the source (SHA-256 of the full record), 5,298,108 exact duplicates and 13 invalid ratings (removed and counted), category sizes from 16K to 67M reviews (minimum-review thresholds and per-category baselines), 58% of products without a price (price kept out of the warning rule), metadata that is a single snapshot (SCD2 implemented, change history demonstrated with labeled simulated changes), and a sharp drop in review volume after April 2023 (March 2023 used as the demonstration month, September 2023 excluded as partial).

## Architecture

```mermaid
flowchart LR
    HF[Hugging Face<br/>Amazon Reviews 2023<br/>66 JSONL.gz files] --> GCS[(Google Cloud Storage<br/>raw landing)]
    GCS --> DBX[Databricks PySpark<br/>profiling all 33 categories]
    GCS --> SQLDB[(Cloud SQL MySQL<br/>normalized OLTP slice)]
    GCS -->|external stage| B
    subgraph SF[Snowflake · AMAZON_REVIEWS]
        B[BRONZE<br/>raw JSON, 66 views] --> S[SILVER<br/>typed, deduplicated]
        S --> G[GOLD<br/>star schema + SCD2<br/>FACT_PRODUCT_MONTH]
        G --> A[APP<br/>small serving tables<br/>+ reconciliation]
    end
    NB[Analysis notebook<br/>Fisher + BH, TF-IDF] -->|results| A
    G --> NB
    A --> ST[Streamlit dashboard<br/>Docker on Cloud Run]
    A --> MCP[MCP server<br/>6 read-only tools] --> CL[Claude]
```

| Tool | Job |
|---|---|
| Google Cloud Storage | landing zone for the 66 raw files |
| Databricks (PySpark) | profiling and data-quality counts across all 33 categories, cross-check of Silver |
| Cloud SQL (MySQL) | normalized operational slice that shows the OLTP to OLAP path |
| Snowflake | Bronze, Silver, Gold warehouse and the APP serving layer |
| Streamlit in Docker on Cloud Run | dashboard for managers |
| Claude with an MCP server | natural-language exploration through predefined, read-only tools |

### Layers

| Layer | Schema | What happens | Rows |
|---|---|---|---|
| Bronze | `RAW`, `BRONZE` | raw JSON loaded as is, one view per file | 542,733,970 |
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

* Bronze: 66 of 66 files loaded with 0 parse errors, file counts match the Hugging Face statistics.
* Silver: 507,730,787 − 5,298,108 duplicates − 13 invalid = 502,432,666. 0 reviews without a product.
* Gold: 7 of 7 checks pass (fact = Silver, no missing keys, monthly table = fact, one current version per product).
* App: `sql/app/03_reconciliation.sql` checks every serving table against Gold and stores the result in `APP.RECONCILIATION`, which the dashboard shows.
* Cases: Flamingals and the power bank were recomputed from Silver review rows and match Gold.

## Queries

Analysis queries are in `sql/analysis/` (taken from the notebook) and the serving layer is in `sql/app/`:

| File | What it shows |
|---|---|
| `01_category_rating_distribution.sql` | star distribution and low-rating share for 33 categories over 502M rows |
| `02_category_monthly_trend.sql` | category × month time grain |
| `03_product_metadata_quality.sql` | missing values and price outliers on current SCD2 rows |
| `04_march_2023_rising_with_product.sql` | rising products joined to the product dimension |
| `05_consecutive_rising_self_join.sql` | two months rising in a row, self-join with `DATEADD` |
| `06_threshold_sensitivity.sql` | how the list changes at 20, 30, 50 and 100 reviews |
| `07_verified_vs_unverified.sql` | verified purchase association by category |
| `08_text_sample_hash_qualify.sql` | reproducible balanced sample with `HASH` and `QUALIFY ROW_NUMBER()` |
| `09_silver_gold_reconciliation.sql` | Silver vs Gold totals |
| `10_case_check_from_silver.sql` | case recomputed by variant from Silver |
| `sql/app/02_build_app_schema.sql` | one scan of the fact table joined to `DIM_DATE` and `DIM_CATEGORY`, then all serving tables |

Performance: the 502M-row fact table is scanned once to build `APP.CATEGORY_MONTH_STATUS`. Every dashboard and Claude request then reads tables of a few thousand rows on an X-Small warehouse with a credit cap, so a click costs almost nothing.

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**1. Pipeline** (Snowflake notebooks, run in order, all re-runnable): `01` connect to GCS, `02_bronze_load`, `02b_bronze_views`, `03_silver_clean`, `04_gold_model`. Then the analysis notebook `notebooks/04_Full_Category_EDA_Validation.ipynb`.

**2. Serving layer**

```bash
# once, by the account owner: sql/app/00_admin_setup.sql
./scripts/make_keypair.sh                       # public key goes into 00_admin_setup.sql
cp .env.example .env                            # fill in, never commit
SNOWFLAKE_ROLE=APP_BUILDER python scripts/load_analysis_results.py
# then run sql/app/02_build_app_schema.sql and sql/app/03_reconciliation.sql in Snowsight
```

**3. Dashboard**

```bash
DATA_BACKEND=local streamlit run app/streamlit_app.py      # offline, from data/local CSVs
set -a; source .env; set +a; streamlit run app/streamlit_app.py   # live on Snowflake
```

Cloud Run deployment: `docs/deploy_cloud_run.md`.

**4. Claude over MCP**: copy `docs/claude_desktop_config.example.json` into Claude Desktop's config with your paths, restart Claude, and ask for example "Which Health and Household products are on the March 2023 warning list, and what do their reviews say?"

Tools: `get_overview`, `list_early_warning`, `get_product_detail`, `compare_categories`, `get_monthly_trend`, `get_review_phrases`. All are predefined queries on the APP schema through a read-only role.

No keys, passwords or connection strings are stored in this repo. Secrets live in `.env` and `secrets/` locally and in Secret Manager on Cloud Run.

## Limitations

Reviews are observational and self-selected, so findings are associations, not causes, and do not represent all customers. A flag is a lead for investigation, not a confirmed defect. Review volume is not sales. Prices and titles come from one metadata snapshot. Some reviews were edited after posting. Fisher tests assume independent reviews, and dependence can affect false-discovery control. Text phrase shares use 3,000 sampled reviews per group and are not complaint prevalence.

## Team

| Member | Owned |
|---|---|
| Yuki Wang | ingestion to Cloud Storage, PySpark profiling |
| Gloria Zhong | Snowflake Bronze, Silver and Gold, SCD2, reconciliation |
| Xintong Hu | EDA, statistical testing, text analysis, case validation |
| Jiefei Lan | APP serving layer, Streamlit dashboard, Cloud Run, MCP server, repo |

## Source

McAuley Lab, Amazon Reviews 2023. https://amazon-reviews-2023.github.io/ · https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023
