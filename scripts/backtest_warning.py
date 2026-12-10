"""Back-test the early-warning rule on twelve months, April 2022 to March 2023.

For every month it repeats the March 2023 method on the same Gold table:
products with at least 30 reviews in the month and the month before, a
one-sided Fisher exact test on each comparison, and Benjamini-Hochberg
correction within the month. Then it checks the month after each flag:
does the product's low-rating share stay above its pre-flag level, and does
it get worse again? Products that rose but were not flagged are the
comparison group.

Outputs (re-runnable, each file is replaced):
    data/local/backtest_monthly.csv   one row per test month plus an overall row
    data/local/backtest_flags.csv     every flagged product-month

Usage, from the repo folder, with the Python that runs the MCP server:
    python scripts/backtest_warning.py

Credentials come from environment variables (see .env.example). If they are
not set, the script reads the env block of the amazon-reviews-warehouse
server in the Claude Desktop config. It reads one Gold table with the
read-only role and writes nothing to Snowflake.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import hypergeom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "local"
CLAUDE_CONFIG = Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"

FIRST_MONTH, LAST_MONTH = "2022-04-01", "2023-03-01"
MIN_REVIEWS = 30
Q_CUTOFF = 0.05

SQL = f"""
WITH eligible AS (
    SELECT category, parent_asin, month_start,
           prev_n_reviews, prev_n_low, n_reviews, n_low
    FROM AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH
    WHERE is_eligible
      AND month_start BETWEEN '{FIRST_MONTH}'::DATE AND '{LAST_MONTH}'::DATE
)
SELECT e.*,
       nx.n_reviews AS next_n_reviews,
       nx.n_low     AS next_n_low
FROM eligible e
LEFT JOIN AMAZON_REVIEWS.GOLD.FACT_PRODUCT_MONTH nx
       ON  nx.category    = e.category
       AND nx.parent_asin = e.parent_asin
       AND nx.month_start = DATEADD('month', 1, e.month_start)
       AND nx.month_start BETWEEN DATEADD('month', 1, '{FIRST_MONTH}'::DATE)
                              AND DATEADD('month', 1, '{LAST_MONTH}'::DATE)
"""


def load_credentials() -> None:
    """Use env vars if set, otherwise the Claude Desktop MCP config."""
    if os.getenv("SNOWFLAKE_ACCOUNT"):
        return
    if CLAUDE_CONFIG.exists():
        servers = json.loads(CLAUDE_CONFIG.read_text()).get("mcpServers", {})
        env = servers.get("amazon-reviews-warehouse", {}).get("env", {})
        for key, value in env.items():
            os.environ.setdefault(key, value)
    if not os.getenv("SNOWFLAKE_ACCOUNT"):
        sys.exit("No Snowflake credentials found. Set the variables in .env.example first.")


def bh(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted p values."""
    m = len(p)
    order = np.argsort(p)
    ranked = p[order] * m / np.arange(1, m + 1)
    q = np.empty(m)
    q[order] = np.minimum.accumulate(ranked[::-1])[::-1]
    return np.minimum(q, 1.0)


def run_tests(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    n, k = df.n_reviews.to_numpy(), df.n_low.to_numpy()
    pn, pk = df.prev_n_reviews.to_numpy(), df.prev_n_low.to_numpy()
    # One-sided Fisher exact test: is the low share higher this month than last month?
    df["p_value"] = hypergeom.sf(k - 1, n + pn, k + pk, n)
    df["q_value_bh"] = df.groupby("month_start")["p_value"].transform(lambda s: bh(s.to_numpy()))
    df["low_share"] = k / n
    df["prev_low_share"] = pk / pn
    df["is_rising"] = df.low_share > df.prev_low_share
    df["is_flagged"] = df.q_value_bh <= Q_CUTOFF
    nn = df.next_n_reviews.fillna(0)
    df["has_next"] = nn >= MIN_REVIEWS
    df["next_low_share"] = np.where(df.has_next, df.next_n_low.fillna(0) / nn.where(nn > 0, 1), np.nan)
    df["stays_above_before"] = df.has_next & (df.next_low_share > df.prev_low_share)
    df["worse_again"] = df.has_next & (df.next_low_share >= df.low_share)
    return df


def pct(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else float("nan")


def summarise(g: pd.DataFrame, label: str) -> dict:
    flag = g[g.is_flagged]
    rise = g[g.is_rising & ~g.is_flagged]
    fn, rn = int(flag.has_next.sum()), int(rise.has_next.sum())
    return {
        "test_month": label,
        "eligible": len(g),
        "rising": int(g.is_rising.sum()),
        "flagged": len(flag),
        "flagged_with_next_month": fn,
        "flagged_stays_above_before_pct": pct(int(flag.stays_above_before.sum()), fn),
        "flagged_worse_again_pct": pct(int(flag.worse_again.sum()), fn),
        "rising_not_flagged_with_next_month": rn,
        "rising_not_flagged_stays_above_before_pct": pct(int(rise.stays_above_before.sum()), rn),
        "rising_not_flagged_worse_again_pct": pct(int(rise.worse_again.sum()), rn),
    }


def main(df: pd.DataFrame | None = None) -> pd.DataFrame:
    if df is None:
        load_credentials()
        from core.repository import SnowflakeRepository

        print("Reading GOLD.FACT_PRODUCT_MONTH for April 2022 to March 2023 ...")
        df = SnowflakeRepository().query(SQL)
    df.columns = [c.lower() for c in df.columns]
    df["month_start"] = pd.to_datetime(df.month_start).dt.strftime("%Y-%m")
    for col in ["prev_n_reviews", "prev_n_low", "n_reviews", "n_low", "next_n_reviews", "next_n_low"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = run_tests(df)

    march = df[df.month_start == "2023-03"]
    print(f"Check against the March 2023 analysis: {len(march)} comparisons (expect 9,993), "
          f"{int(march.is_flagged.sum())} flagged (expect 16)")

    rows = [summarise(g, m) for m, g in df.groupby("month_start")]
    rows.append(summarise(df, "All 12 months"))
    monthly = pd.DataFrame(rows)

    OUT.mkdir(parents=True, exist_ok=True)
    monthly.to_csv(OUT / "backtest_monthly.csv", index=False)
    cols = ["month_start", "category", "parent_asin", "prev_n_reviews", "prev_n_low",
            "n_reviews", "n_low", "p_value", "q_value_bh", "next_n_reviews", "next_n_low",
            "stays_above_before", "worse_again"]
    df[df.is_flagged][cols].sort_values(["month_start", "q_value_bh"]).to_csv(
        OUT / "backtest_flags.csv", index=False)

    pd.set_option("display.width", 200)
    print(monthly.to_string(index=False))
    print(f"\nWrote {OUT / 'backtest_monthly.csv'} and {OUT / 'backtest_flags.csv'}")
    return monthly


if __name__ == "__main__":
    main()
