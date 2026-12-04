"""Read-only MCP server: lets Claude explore the Amazon Reviews warehouse.

Every tool runs a predefined query against the small serving tables in
AMAZON_REVIEWS.APP (or the local CSV exports in offline mode). There is no
free-form SQL tool, and the Snowflake role is read-only, so Claude cannot
change data or run expensive scans of the 502M-row fact table.

Run:  python mcp_server/server.py          (stdio, for Claude Desktop)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.repository import DEMO_MONTH, MIN_REVIEWS, TEXT_SAMPLE_PER_GROUP, get_repository  # noqa: E402

mcp = FastMCP(
    "amazon-reviews-warehouse",
    instructions=(
        "Amazon Reviews 2023 (33 categories, 502M cleaned reviews) early-warning warehouse. "
        "Low rating = 1 or 2 stars. A product-month comparison needs at least 30 reviews in both months. "
        "The warning month is March 2023 compared with February 2023. Significance uses one-sided Fisher "
        "exact tests with Benjamini-Hochberg q values across 9,993 comparisons; 16 products pass q <= 0.05. "
        "All percentages are percentage points (0-100). Present warnings as historical leads for "
        "investigation, never as confirmed defects or causes. Review volume is not sales."
    ),
)

_repo = None


def repo():
    global _repo
    if _repo is None:
        _repo = get_repository()
    return _repo


def _records(df: pd.DataFrame | None, digits: int = 4) -> list[dict]:
    if df is None:
        return []
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
        elif pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(digits)
    return json.loads(out.to_json(orient="records", date_format="iso"))


@mcp.tool()
def get_overview() -> dict:
    """Headline numbers, definitions and the warning funnel for the whole dataset.

    Call this first to ground any answer about the project.
    """
    k = repo().kpis()
    return {
        "data_source": repo().backend,
        "kpis": k,
        "definitions": {
            "low_rating": "1 or 2 stars",
            "eligible": f"both months have at least {MIN_REVIEWS} reviews",
            "warning_month": DEMO_MONTH,
            "significance": "one-sided Fisher exact test, Benjamini-Hochberg q <= 0.05",
        },
        "threshold_sensitivity": _records(repo().threshold_sensitivity()),
        "caveats": [
            "Reviews are observational and self-selected; findings are associations.",
            "Volume falls sharply after April 2023; September 2023 is partial.",
            "Prices and titles are a metadata snapshot, not values at review time.",
        ],
    }


@mcp.tool()
def list_early_warning(
    category: str | None = None,
    significant_only: bool = True,
    min_reviews: int = 30,
    max_q: float = 0.05,
    limit: int = 20,
) -> dict:
    """Products whose low-rating share rose from February to March 2023.

    Args:
        category: exact category name such as "Home_and_Kitchen"; omit for all 33.
        significant_only: True keeps only BH-adjusted q <= max_q with an increase.
            False returns all eligible comparisons sorted by q value.
        min_reviews: minimum reviews in EACH month (30, 50 or 100 are typical).
        max_q: q-value cutoff when significant_only is True.
        limit: maximum rows (1-100).
    """
    limit = max(1, min(int(limit), 100))
    df = repo().early_warning(
        significant_only=significant_only, category=category,
        min_reviews=max(MIN_REVIEWS, int(min_reviews)), max_q=float(max_q),
    )
    return {
        "rows_matching": int(len(df)),
        "note": "q values were adjusted across all 9,993 comparisons; filters do not re-adjust them.",
        "products": _records(df.head(limit)),
    }


@mcp.tool()
def get_product_detail(category: str, parent_asin: str, review_limit: int = 10) -> dict:
    """Everything known about one product: Feb vs Mar 2023 test result, category
    baseline, monthly history (Jan 2022 - Aug 2023) and sample review text.

    Review text is available only for the 16 significant products, and only
    when the server is connected to Snowflake.
    """
    r = repo()
    ew = r.early_warning(significant_only=False)
    row = ew[(ew["category"] == category) & (ew["parent_asin"] == parent_asin)]
    cm = r.category_month(category)
    base = cm[cm["month_start"] == pd.Timestamp(DEMO_MONTH)]
    return {
        "comparison_feb_to_mar_2023": _records(row),
        "category_low_rating_pct_mar_2023": (
            float(base["low_rating_pct"].iloc[0]) if len(base) else None
        ),
        "monthly_history": _records(r.product_trend(category, parent_asin)),
        "review_samples": _records(
            r.review_samples(category, parent_asin, limit=max(1, min(int(review_limit), 50)))
        ),
        "found": bool(len(row)),
    }


@mcp.tool()
def compare_categories(sort_by: str = "low_rating_pct") -> dict:
    """Low-rating share, average rating, volume, verified-purchase gap and
    missing-price share for all 33 categories.

    Args:
        sort_by: one of low_rating_pct, review_count, avg_rating, verified_gap_pp, missing_price_pct.
    """
    r = repo()
    cs = r.category_summary()[["category", "review_count", "avg_rating", "low_rating_pct"]]
    v = r.verified_summary().pivot(index="category", columns="purchase_status", values="low_rating_pct")
    v = v.rename(columns={"Verified": "verified_low_pct", "Unverified": "unverified_low_pct"}).reset_index()
    v["verified_gap_pp"] = v["verified_low_pct"] - v["unverified_low_pct"]
    pq = r.product_quality()[["category", "product_count", "missing_price_pct"]]
    df = cs.merge(v[["category", "verified_low_pct", "unverified_low_pct", "verified_gap_pp"]], on="category", how="left")
    df = df.merge(pq, on="category", how="left")
    if sort_by not in df.columns:
        sort_by = "low_rating_pct"
    df = df.sort_values(sort_by, ascending=False)
    return {
        "overall_low_rating_pct": r.kpis()["low_rating_pct"],
        "verified_window": "2022-04-01 to 2023-03-31",
        "categories": _records(df),
    }


@mcp.tool()
def get_monthly_trend(categories: list[str] | None = None, start: str = "2018-01-01") -> dict:
    """Monthly review count and low-rating share (computed from summed counts).

    Args:
        categories: list of exact category names; omit for all 33 combined.
        start: first month, YYYY-MM-DD. September 2023 (partial) is excluded.
    """
    df = repo().monthly_trend(categories=categories or None, start=start)
    return {"months": _records(df[["month_start", "review_count", "low_rating_pct", "avg_rating"]])}


@mcp.tool()
def get_review_phrases(n: int = 15) -> dict:
    """Two-word phrases that best separate low (1-2 star) from high (4-5 star)
    reviews: Cell Phones and Accessories, Apr 2022 - Mar 2023, 3,000 sampled
    reviews per group. Percentages use each group's 3,000 reviews as the
    denominator and are not the share of all complaints.
    """
    t = repo().text_phrases(n=max(1, min(int(n), 50)))
    cols = ["phrase", "low_pct", "high_pct", "low_review_count", "high_review_count"]
    return {
        "sample_per_group": TEXT_SAMPLE_PER_GROUP,
        "typical_of_low_ratings": _records(t["low"][cols]),
        "typical_of_high_ratings": _records(t["high"][cols]),
    }


if __name__ == "__main__":
    mcp.run()
