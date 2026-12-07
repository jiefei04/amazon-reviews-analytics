"""Shared, read-only data access for the Streamlit app and the MCP server.

Two backends return the same DataFrame shapes:

* ``snowflake``: queries the small serving tables in AMAZON_REVIEWS.APP
  (built from GOLD by sql/app/01_build_app_schema.sql).
* ``local``: reads the aggregate CSVs exported from Snowflake into data/local.
  Used for development and as an offline fallback for the demo.

Column names are lower case in both backends. Percentages are in percentage
points (0 to 100). LOW_SHARE_CHANGE from GOLD is a proportion, so it is always
multiplied by 100 before it is shown.
"""

from __future__ import annotations

import os
import warnings
from functools import lru_cache
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
warnings.filterwarnings("ignore", category=FutureWarning, module="snowflake")
warnings.filterwarnings("ignore", message="Connection was not explicitly closed")

LOCAL_DIR = Path(os.getenv("LOCAL_DATA_DIR", REPO_ROOT / "data" / "local"))

# Business rules agreed by the team (see README "Definitions").
MIN_REVIEWS = 30          # both months need at least 30 reviews
DEMO_MONTH = "2023-03-01"  # fixed historical warning month
TEXT_SAMPLE_PER_GROUP = 3000
INCOMPLETE_MONTH = "2023-09-01"  # partial month, excluded from trends


def _lower(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [c.lower() for c in df.columns]
    return df


# --------------------------------------------------------------------------
# Base class: every public method is a predefined, read-only question.
# --------------------------------------------------------------------------
class Repository:
    backend = "base"

    # raw tables ------------------------------------------------------------
    def _category_month(self) -> pd.DataFrame: ...
    def _category_summary(self) -> pd.DataFrame: ...
    def _product_quality(self) -> pd.DataFrame: ...
    def _verified_summary(self) -> pd.DataFrame: ...
    def _tests(self) -> pd.DataFrame: ...
    def _text_phrases(self) -> pd.DataFrame: ...
    def _descriptive_top50(self) -> pd.DataFrame: ...
    def _consecutive_top20(self) -> pd.DataFrame: ...
    def _product_titles(self) -> pd.DataFrame: ...

    # derived questions -----------------------------------------------------
    def kpis(self) -> dict:
        cs = self._category_summary()
        pq = self._product_quality()
        cm = self._category_month()
        reviews = int(cs["review_count"].sum())
        low = int(cs["star_1"].sum() + cs["star_2"].sum())
        tests = self._tests()
        return {
            "categories": int(cs["category"].nunique()),
            "reviews": reviews,
            "products": int(pq["product_count"].sum()),
            "low_rating_pct": round(100 * low / reviews, 2),
            "avg_rating": round(
                float((cs["avg_rating"] * cs["review_count"]).sum() / reviews), 3
            ),
            "first_month": str(pd.to_datetime(cm["month_start"]).min().date()),
            "last_month": str(pd.to_datetime(cm["month_start"]).max().date()),
            "eligible_comparisons": int(len(tests)),
            "rising_comparisons": int((tests["increase_pp"] > 0).sum()),
            "p_le_005": int((tests["p_value"] <= 0.05).sum()),
            "significant_bh": int(tests["passes_bh_005"].sum()),
        }

    def category_summary(self) -> pd.DataFrame:
        df = self._category_summary().copy()
        df["low_rating_count"] = df["star_1"] + df["star_2"]
        df["category_name"] = df["category"].str.replace("_", " ")
        return df.sort_values("review_count", ascending=False).reset_index(drop=True)

    def monthly_trend(
        self,
        categories: list[str] | None = None,
        start: str = "2005-01-01",
        exclude_incomplete: bool = True,
    ) -> pd.DataFrame:
        """Monthly volume and low-rating share, optionally for some categories.

        Shares are computed from summed counts, never by averaging percentages.
        """
        cm = self._category_month().copy()
        cm["month_start"] = pd.to_datetime(cm["month_start"])
        if categories:
            cm = cm[cm["category"].isin(categories)]
        cm = cm[cm["month_start"] >= pd.Timestamp(start)]
        if exclude_incomplete:
            cm = cm[cm["month_start"] < pd.Timestamp(INCOMPLETE_MONTH)]
        out = (
            cm.groupby("month_start")[["review_count", "rating_sum", "low_rating_count"]]
            .sum()
            .reset_index()
        )
        out["low_rating_pct"] = 100 * out["low_rating_count"] / out["review_count"]
        out["avg_rating"] = out["rating_sum"] / out["review_count"]
        return out

    def category_month(self, category: str) -> pd.DataFrame:
        cm = self._category_month()
        cm = cm[cm["category"] == category].copy()
        cm["month_start"] = pd.to_datetime(cm["month_start"])
        return cm.sort_values("month_start")

    def early_warning(
        self,
        significant_only: bool = True,
        category: str | None = None,
        min_reviews: int = MIN_REVIEWS,
        max_q: float = 0.05,
        limit: int | None = None,
    ) -> pd.DataFrame:
        """February to March 2023 comparisons with Fisher p and BH q values.

        q values were adjusted across all 9,993 eligible comparisons by the
        analysis notebook. Filtering here does not re-adjust them.
        """
        t = self._tests().copy()
        t = t[(t["prev_n_reviews"] >= min_reviews) & (t["n_reviews"] >= min_reviews)]
        if significant_only:
            t = t[(t["q_value_bh"] <= max_q) & (t["increase_pp"] > 0)]
        if category:
            t = t[t["category"] == category]
        t["prev_low_pct"] = 100 * t["prev_n_low"] / t["prev_n_reviews"]
        t["low_pct"] = 100 * t["n_low"] / t["n_reviews"]
        titles = self._product_titles()
        if titles is not None and len(titles):
            t = t.merge(titles, on=["category", "parent_asin"], how="left")
        else:
            t["product_title"], t["store"] = None, None
        t["product_title"] = t["product_title"].fillna(t["parent_asin"])
        t = t.sort_values(["q_value_bh", "increase_pp"], ascending=[True, False])
        cols = [
            "category", "parent_asin", "product_title", "store",
            "prev_n_reviews", "prev_n_low", "prev_low_pct",
            "n_reviews", "n_low", "low_pct", "increase_pp",
            "z_score", "p_value", "q_value_bh",
        ]
        t = t[cols].reset_index(drop=True)
        return t.head(limit) if limit else t

    def threshold_sensitivity(self) -> pd.DataFrame:
        t = self._tests()
        rows = []
        for m in (30, 50, 100):
            s = t[(t["prev_n_reviews"] >= m) & (t["n_reviews"] >= m)]
            rows.append({
                "min_reviews_each_month": m,
                "eligible_comparisons": len(s),
                "rising": int((s["increase_pp"] > 0).sum()),
                "significant_bh_005": int(s["passes_bh_005"].sum()),
            })
        return pd.DataFrame(rows)

    def descriptive_lists(self) -> dict[str, pd.DataFrame]:
        return {
            "top50_rising": self._descriptive_top50(),
            "consecutive_top20": self._consecutive_top20(),
        }

    def verified_summary(self) -> pd.DataFrame:
        return self._verified_summary().copy()

    def verified_overall(self) -> pd.DataFrame:
        v = self._verified_summary()
        g = v.groupby("purchase_status")[["review_count", "rating_sum", "low_rating_count"]].sum()
        g["low_rating_pct"] = 100 * g["low_rating_count"] / g["review_count"]
        g["avg_rating"] = g["rating_sum"] / g["review_count"]
        return g.reset_index()

    def product_quality(self) -> pd.DataFrame:
        return self._product_quality().sort_values("product_count", ascending=False)

    def text_phrases(self, n: int = 15) -> dict[str, pd.DataFrame]:
        p = self._text_phrases().copy()
        p["low_pct"] = 100 * p["low_review_count"] / TEXT_SAMPLE_PER_GROUP
        p["high_pct"] = 100 * p["high_review_count"] / TEXT_SAMPLE_PER_GROUP
        return {
            "low": p.nlargest(n, "low_minus_high").reset_index(drop=True),
            "high": p.nsmallest(n, "low_minus_high").reset_index(drop=True),
        }

    def phrase_lookup(self, phrases: list[str]) -> pd.DataFrame:
        p = self._text_phrases().copy()
        p["low_pct"] = 100 * p["low_review_count"] / TEXT_SAMPLE_PER_GROUP
        p["high_pct"] = 100 * p["high_review_count"] / TEXT_SAMPLE_PER_GROUP
        return p[p["phrase"].isin(phrases)].set_index("phrase").reindex(phrases).dropna(how="all").reset_index()

    # Snowflake only (return None locally) -----------------------------------
    def product_trend(self, category: str, parent_asin: str) -> pd.DataFrame | None:
        return None

    def review_samples(self, category: str, parent_asin: str, limit: int = 10) -> pd.DataFrame | None:
        return None

    def reconciliation(self) -> pd.DataFrame | None:
        return None


# --------------------------------------------------------------------------
# Local CSV backend
# --------------------------------------------------------------------------
class LocalRepository(Repository):
    backend = "local"

    def __init__(self, folder: Path = LOCAL_DIR):
        self.folder = Path(folder)

    @lru_cache(maxsize=None)
    def _read(self, name: str) -> pd.DataFrame:
        return _lower(pd.read_csv(self.folder / name, encoding="utf-8-sig"))

    def _category_month(self):
        return self._read("category_month.csv")

    def _category_summary(self):
        return self._read("category_summary.csv")

    def _product_quality(self):
        return self._read("product_quality.csv")

    def _verified_summary(self):
        return self._read("verified_summary.csv")

    def _tests(self):
        t = self._read("march_2023_statistical_tests.csv").copy()
        t["passes_bh_005"] = t["passes_bh_005"].astype(str).str.lower().eq("true")
        return t

    def _text_phrases(self):
        return self._read("text_phrase_tfidf.csv")

    def _descriptive_top50(self):
        return self._read("march_2023_rising_top50.csv")

    def _consecutive_top20(self):
        return self._read("march_2023_consecutive_top20.csv")

    def _product_titles(self):
        t = self._read("march_2023_rising_top50.csv")
        return t[["category", "parent_asin", "product_title", "store"]].drop_duplicates(
            ["category", "parent_asin"]
        )


# --------------------------------------------------------------------------
# Snowflake backend (key-pair auth, read-only role)
# --------------------------------------------------------------------------
class SnowflakeRepository(Repository):
    backend = "snowflake"

    def __init__(self, schema: str | None = None):
        self.db = os.getenv("SNOWFLAKE_DATABASE", "AMAZON_REVIEWS")
        self.schema = schema or os.getenv("SNOWFLAKE_SCHEMA", "APP")
        self._conn = None
        self._cache: dict[str, pd.DataFrame] = {}

    # connection ------------------------------------------------------------
    def _connect(self):
        if self._conn is not None:
            return self._conn
        import snowflake.connector

        params = dict(
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            user=os.environ["SNOWFLAKE_USER"],
            role=os.getenv("SNOWFLAKE_ROLE", "TEAM_READER"),
            warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "TEAM_WH"),
            database=self.db,
            schema=self.schema,
            client_session_keep_alive=False,
            session_parameters={"QUERY_TAG": "amazon_reviews_app"},
        )
        key_path = os.getenv("SNOWFLAKE_PRIVATE_KEY_PATH")
        key_text = os.getenv("SNOWFLAKE_PRIVATE_KEY")
        if key_path or key_text:
            from cryptography.hazmat.primitives import serialization

            raw = key_text.encode() if key_text else Path(key_path).read_bytes()
            pw = os.getenv("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE")
            key = serialization.load_pem_private_key(raw, password=pw.encode() if pw else None)
            params["private_key"] = key.private_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        elif os.getenv("SNOWFLAKE_AUTHENTICATOR"):
            params["authenticator"] = os.environ["SNOWFLAKE_AUTHENTICATOR"]
        else:
            params["password"] = os.environ["SNOWFLAKE_PASSWORD"]
        self._conn = snowflake.connector.connect(**params)
        return self._conn

    def _run(self, sql: str, params: dict | None) -> pd.DataFrame:
        cur = self._connect().cursor()
        try:
            cur.execute(sql, params or {})
            return cur.fetch_pandas_all()
        finally:
            cur.close()

    def query(self, sql: str, params: dict | None = None) -> pd.DataFrame:
        try:
            df = self._run(sql, params)
        except Exception as exc:
            # A Snowflake session expires after a few idle hours. Reconnect once.
            if "Reauthentication" not in type(exc).__name__ and "expired" not in str(exc).lower():
                raise
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
            df = self._run(sql, params)
        df = _lower(df)
        for c in df.columns:
            if df[c].dtype == object:
                try:
                    df[c] = pd.to_numeric(df[c])
                except (ValueError, TypeError):
                    pass
        return df

    def _table(self, name: str) -> pd.DataFrame:
        if name not in self._cache:
            self._cache[name] = self.query(f"SELECT * FROM {self.db}.{self.schema}.{name}")
        return self._cache[name]

    # raw tables ------------------------------------------------------------
    def _category_month(self):
        return self._table("CATEGORY_MONTH")

    def _category_summary(self):
        return self._table("CATEGORY_SUMMARY")

    def _product_quality(self):
        return self._table("PRODUCT_QUALITY")

    def _verified_summary(self):
        return self._table("VERIFIED_SUMMARY")

    def _tests(self):
        t = self._table("MARCH_2023_TESTS").copy()
        t["passes_bh_005"] = t["passes_bh_005"].astype(str).str.lower().eq("true")
        return t

    def _text_phrases(self):
        return self._table("TEXT_PHRASE_TFIDF")

    def _descriptive_top50(self):
        return self._table("RISING_TOP50_2023_03")

    def _consecutive_top20(self):
        return self._table("CONSECUTIVE_RISING_TOP20")

    def _product_titles(self):
        return self._table("WATCHLIST_PRODUCTS")[["category", "parent_asin", "product_title", "store"]]

    # Snowflake-only questions ---------------------------------------------
    def product_trend(self, category, parent_asin):
        df = self.query(
            f"""SELECT month_start, n_reviews, n_low,
                       ROUND(100 * low_share, 2) AS low_rating_pct
                FROM {self.db}.{self.schema}.WATCHLIST_PRODUCT_MONTH
                WHERE category = %(c)s AND parent_asin = %(a)s
                ORDER BY month_start""",
            {"c": category, "a": parent_asin},
        )
        df["month_start"] = pd.to_datetime(df["month_start"])
        return df

    def review_samples(self, category, parent_asin, limit=10):
        return self.query(
            f"""SELECT review_date, rating, verified_purchase, review_title, review_text
                FROM {self.db}.{self.schema}.WATCHLIST_REVIEW_SAMPLES
                WHERE category = %(c)s AND parent_asin = %(a)s
                ORDER BY review_date DESC, review_id
                LIMIT %(n)s""",
            {"c": category, "a": parent_asin, "n": int(limit)},
        )

    def reconciliation(self):
        return self._table("RECONCILIATION")


def get_repository() -> Repository:
    backend = os.getenv("DATA_BACKEND", "local").lower()
    if backend == "snowflake":
        return SnowflakeRepository()
    return LocalRepository()
