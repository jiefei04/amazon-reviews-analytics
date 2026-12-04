"""Amazon Reviews Early-Warning Dashboard.

Which products have a rising share of 1-2 star reviews, and which of those
deserve a seller's attention first?

Run locally:   DATA_BACKEND=local streamlit run app/streamlit_app.py
Run on Snowflake serving tables:  DATA_BACKEND=snowflake (see README)
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.repository import MIN_REVIEWS, TEXT_SAMPLE_PER_GROUP, get_repository  # noqa: E402

st.set_page_config(page_title="Amazon Reviews Early Warning", page_icon="📦", layout="wide")

# Palette (validated reference palette, light mode)
BLUE = "#257de0"     # all reviews / high ratings / volume
ORANGE = "#f47230"   # low ratings (1-2 stars)
GRAY = "#8a8a8a"     # baselines and reference lines
AXIS = dict(gridOpacity=0.25, domain=False, tickColor="#cccccc", labelColor="#555555", titleColor="#555555")


def themed(chart: alt.Chart) -> alt.Chart:
    return chart.configure_axis(**AXIS).configure_view(stroke=None).configure_legend(
        orient="top", labelColor="#333333", titleColor="#555555"
    )


@st.cache_resource
def repo():
    return get_repository()


@st.cache_data(ttl=3600, show_spinner=False)
def load(name: str, **kwargs):
    return getattr(repo(), name)(**kwargs)


R = repo()


def pct(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}%"


def nice_cat(s: pd.Series) -> pd.Series:
    return s.str.replace("_", " ", regex=False)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
PAGES = [
    "Overview",
    "Early-warning list",
    "Product drill-down",
    "Categories",
    "Trends over time",
    "What customers say",
    "Verified purchases",
    "Data quality and reconciliation",
]
with st.sidebar:
    st.markdown("### Amazon Reviews\n**Early-warning dashboard**")
    page = st.radio("Page", PAGES, label_visibility="collapsed")
    st.divider()
    src = "Snowflake · AMAZON_REVIEWS.APP" if R.backend == "snowflake" else "Local CSV exports (offline mode)"
    st.caption(f"Data source: {src}")
    st.caption(
        "Low rating = 1 or 2 stars. A product is compared only when both months "
        f"have at least {MIN_REVIEWS} reviews. Warnings are historical leads for "
        "investigation, not confirmed defects."
    )

K = load("kpis")


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------
def page_overview():
    st.title("Which products should a seller investigate first?")
    st.markdown(
        "Average star ratings hide problems. This dashboard tracks the **share of 1–2 star reviews** "
        "for every product, month by month, and flags products whose share jumped. "
        "A statistical test then separates real jumps from noise, so a brand or product manager "
        "gets a short list instead of thousands of alerts."
    )
    c = st.columns(4)
    c[0].metric("Reviews analyzed", f"{K['reviews'] / 1e6:,.1f} M")
    c[1].metric("Products", f"{K['products'] / 1e6:,.1f} M")
    c[2].metric("Categories", K["categories"])
    c[3].metric("Low-rating share", pct(K["low_rating_pct"]))

    st.subheader("From thousands of alerts to 16 products")
    funnel = pd.DataFrame({
        "step": [
            "Eligible product comparisons, Feb → Mar 2023",
            "Low-rating share went up",
            "Unadjusted p ≤ 0.05",
            "Significant after Benjamini–Hochberg (q ≤ 0.05)",
        ],
        "n": [K["eligible_comparisons"], K["rising_comparisons"], K["p_le_005"], K["significant_bh"]],
    })
    funnel["order"] = range(len(funnel))
    funnel["label"] = funnel["n"].map("{:,}".format)
    base = alt.Chart(funnel).encode(
        y=alt.Y("step:N", sort=alt.SortField("order"), title=None, axis=alt.Axis(labelLimit=360)),
        x=alt.X("n:Q", title="Product comparisons", scale=alt.Scale(type="sqrt")),
        tooltip=[alt.Tooltip("step:N", title="Step"), alt.Tooltip("n:Q", title="Comparisons", format=",")],
    )
    bars = base.mark_bar(color=BLUE, cornerRadiusEnd=4, height=26)
    text = base.mark_text(align="left", dx=6, color="#333333").encode(text="label:N")
    st.altair_chart(themed((bars + text).properties(height=200)), width="stretch")
    st.caption("Bar length uses a square-root scale so the small final step stays visible.")

    st.subheader("What we found")
    st.markdown(
        f"""
- **Looking only at “share went up” floods the seller.** {K['rising_comparisons']:,} of {K['eligible_comparisons']:,} eligible products rose in March 2023. Only **{K['significant_bh']}** passed a one-sided Fisher exact test with Benjamini–Hochberg correction.
- **The top case is clear.** Flamingals jeans went from 51% low ratings (18 of 35) in February to 97% (208 of 214) in March. Reviews mention listing photos that did not match, sizing, stretch and returns.
- **Big jumps on small samples are not enough.** A power bank rose from 7% to 54% low ratings between January and March, but the February to March step was not significant (q = 1.00).
- **Category baselines differ a lot**, from 6.1% (Kindle Store) to 25.1% (Subscription Boxes), so a product should be judged against its own category.
- **Verified-purchase reviews are harsher**: 19.9% low ratings vs 10.9% for unverified reviews (Apr 2022 – Mar 2023), in 26 of 33 categories.
"""
    )
    st.subheader("What a seller should do")
    st.markdown(
        """
1. Review the significant list every month, starting with the smallest q value.
2. Read the low-rating reviews for each flagged product (Product drill-down) and check the listing, sizing guide and supplier batch.
3. Treat large jumps that fail the test as a watch list, and re-check next month.
4. Compare each product with its category baseline, not with the site-wide average.
"""
    )


# ---------------------------------------------------------------------------
# Early-warning list
# ---------------------------------------------------------------------------
def page_warning():
    st.title("Early-warning list · March 2023")
    st.markdown(
        "Each row compares a product's low-rating share in **March 2023** with **February 2023**. "
        "The p value comes from a one-sided Fisher exact test, and the q value adjusts it with "
        f"Benjamini–Hochberg across all {K['eligible_comparisons']:,} eligible comparisons."
    )
    cats = ["All"] + sorted(load("category_summary")["category"].tolist())
    f1, f2, f3 = st.columns([2, 1, 1])
    cat = f1.selectbox("Category", cats)
    min_rev = f2.selectbox("Min reviews in each month", [30, 50, 100])
    max_q = f3.selectbox("q value cutoff", [0.05, 0.10, 0.01])
    tab_sig, tab_desc = st.tabs(["Statistically significant", "Descriptive lists (not adjusted)"])

    with tab_sig:
        df = load(
            "early_warning", significant_only=True, category=None if cat == "All" else cat,
            min_reviews=min_rev, max_q=max_q,
        )
        st.markdown(f"**{len(df)} products** meet these filters.")
        if len(df):
            plot = df.copy()
            plot["name"] = plot["product_title"].str.slice(0, 48)
            plot["category_name"] = nice_cat(plot["category"])
            long = pd.concat([
                plot.assign(month="Feb 2023", share=plot["prev_low_pct"], n=plot["prev_n_reviews"]),
                plot.assign(month="Mar 2023", share=plot["low_pct"], n=plot["n_reviews"]),
            ])
            order = plot["name"].tolist()
            tip = [
                alt.Tooltip("product_title:N", title="Product"),
                alt.Tooltip("category_name:N", title="Category"),
                alt.Tooltip("month:N", title="Month"),
                alt.Tooltip("share:Q", title="Low-rating share %", format=".1f"),
                alt.Tooltip("n:Q", title="Reviews", format=","),
                alt.Tooltip("q_value_bh:Q", title="q value", format=".2e"),
            ]
            rule = alt.Chart(plot).mark_rule(color=GRAY, strokeWidth=2).encode(
                y=alt.Y("name:N", sort=order, title=None, axis=alt.Axis(labelLimit=320)),
                x=alt.X("prev_low_pct:Q", title="Low-rating share (%)", scale=alt.Scale(domain=[0, 100])),
                x2="low_pct:Q",
            )
            dots = alt.Chart(long).mark_circle(size=110, opacity=1, stroke="white", strokeWidth=2).encode(
                y=alt.Y("name:N", sort=order),
                x="share:Q",
                color=alt.Color(
                    "month:N", title=None,
                    scale=alt.Scale(domain=["Feb 2023", "Mar 2023"], range=[BLUE, ORANGE]),
                ),
                tooltip=tip,
            )
            st.altair_chart(
                themed((rule + dots).properties(height=max(220, 30 * len(plot)))), width="stretch"
            )
            show = df.assign(category=nice_cat(df["category"]))[[
                "category", "parent_asin", "product_title", "prev_n_low", "prev_n_reviews", "prev_low_pct",
                "n_low", "n_reviews", "low_pct", "increase_pp", "p_value", "q_value_bh",
            ]]
            st.dataframe(
                show, hide_index=True, width="stretch",
                column_config={
                    "category": "Category",
                    "parent_asin": "ASIN",
                    "product_title": st.column_config.TextColumn("Product", width="large"),
                    "prev_n_low": "Feb low", "prev_n_reviews": "Feb reviews",
                    "prev_low_pct": st.column_config.NumberColumn("Feb low %", format="%.1f"),
                    "n_low": "Mar low", "n_reviews": "Mar reviews",
                    "low_pct": st.column_config.NumberColumn("Mar low %", format="%.1f"),
                    "increase_pp": st.column_config.NumberColumn("Change (pp)", format="+%.1f"),
                    "p_value": st.column_config.NumberColumn("p", format="%.2e"),
                    "q_value_bh": st.column_config.NumberColumn("q (BH)", format="%.2e"),
                },
            )
        st.caption(
            "q values were adjusted once across all 9,993 comparisons; filtering this table does not re-adjust them. "
            "Rows without a product title had no title in the source metadata, so the ASIN is shown."
        )
        st.markdown("**How the threshold changes the list**")
        st.dataframe(load("threshold_sensitivity"), hide_index=True)

    with tab_desc:
        st.warning(
            "These lists rank products by the size of the increase only. They are not adjusted for "
            "multiple testing and include many small-sample jumps. Use them as a watch list."
        )
        lists = load("descriptive_lists")
        st.markdown("**Top 50 increases, Feb → Mar 2023**")
        st.dataframe(lists["top50_rising"], hide_index=True, width="stretch")
        st.markdown("**Rose two months in a row (Jan → Feb → Mar 2023), top 20**")
        st.dataframe(lists["consecutive_top20"], hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# Product drill-down
# ---------------------------------------------------------------------------
def page_product():
    st.title("Product drill-down")
    sig = load("early_warning", significant_only=True)
    sig["label"] = (
        sig["product_title"].str.slice(0, 70) + "  ·  " + nice_cat(sig["category"]) + "  ·  " + sig["parent_asin"]
    )
    choice = st.selectbox("Flagged product", sig["label"].tolist())
    row = sig[sig["label"] == choice].iloc[0]

    c = st.columns(4)
    c[0].metric("Feb 2023 low-rating share", pct(row.prev_low_pct, 1))
    c[0].caption(f"{int(row.prev_n_low)} of {int(row.prev_n_reviews)} reviews")
    c[1].metric("Mar 2023 low-rating share", pct(row.low_pct, 1))
    c[1].caption(f"{int(row.n_low)} of {int(row.n_reviews)} reviews")
    c[2].metric("Change", f"+{row.increase_pp:.1f} pp")
    c[3].metric("q value (BH)", f"{row.q_value_bh:.1e}")

    cat_base = load("category_month", category=row.category)
    mar = cat_base[cat_base["month_start"] == pd.Timestamp("2023-03-01")]
    if len(mar):
        st.caption(
            f"Category baseline in March 2023 ({row.category.replace('_', ' ')}): "
            f"{float(mar['low_rating_pct'].iloc[0]):.1f}% low ratings."
        )

    trend = load("product_trend", category=row.category, parent_asin=row.parent_asin)
    if trend is not None and len(trend):
        st.subheader("Monthly low-rating share")
        st.caption("Gray points have fewer than 30 reviews, so their share is unreliable.")
        t = trend.copy()
        t["sample"] = t["n_reviews"].map(lambda n: f"≥ {MIN_REVIEWS} reviews" if n >= MIN_REVIEWS else f"< {MIN_REVIEWS} reviews")
        x = alt.X("month_start:T", title=None, axis=alt.Axis(format="%b %Y", tickCount="month", labelAngle=0))
        line = alt.Chart(t).mark_line(color=ORANGE, strokeWidth=2).encode(
            x=x,
            y=alt.Y("low_rating_pct:Q", title="Low-rating share (%)", scale=alt.Scale(domain=[0, 100])),
        )
        pts = alt.Chart(t).mark_circle(size=80, stroke="white", strokeWidth=2, opacity=1).encode(
            x=x, y="low_rating_pct:Q",
            color=alt.Color("sample:N", title=None,
                            scale=alt.Scale(domain=[f"≥ {MIN_REVIEWS} reviews", f"< {MIN_REVIEWS} reviews"], range=[ORANGE, "#bdbdbd"])),
            tooltip=[alt.Tooltip("month_start:T", title="Month", format="%b %Y"),
                     alt.Tooltip("low_rating_pct:Q", title="Low-rating share %", format=".1f"),
                     alt.Tooltip("n_low:Q", title="Low reviews"),
                     alt.Tooltip("n_reviews:Q", title="Reviews")],
        )
        st.altair_chart(themed((line + pts).properties(height=280)), width="stretch")
    else:
        st.info("Monthly history and review text are served from Snowflake. Offline mode shows the February and March comparison only.")

    samples = load("review_samples", category=row.category, parent_asin=row.parent_asin, limit=20)
    if samples is not None and len(samples):
        st.subheader("What reviewers wrote (Feb – Mar 2023, low ratings first)")
        for _, r in samples.iterrows():
            stars = "★" * int(r.rating) + "☆" * (5 - int(r.rating))
            with st.container(border=True):
                st.markdown(f"**{stars}**  ·  {r.review_date}  ·  {'Verified' if r.verified_purchase else 'Unverified'}")
                if isinstance(r.review_title, str):
                    st.markdown(f"*{r.review_title}*")
                text = r.review_text if isinstance(r.review_text, str) else ""
                st.write(html.unescape(re.sub(r"<br\s*/?>", " ", text)))
    st.caption("A flag is a lead for investigation. It does not prove a defect, a seller problem, or a cause.")


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------
def page_categories():
    st.title("Low-rating share by category")
    cs = load("category_summary")
    overall = K["low_rating_pct"]
    bars = alt.Chart(cs).mark_bar(color=ORANGE, cornerRadiusEnd=4, height=14).encode(
        y=alt.Y("category_name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X("low_rating_pct:Q", title="Share of 1–2 star reviews (%)"),
        tooltip=[alt.Tooltip("category_name:N", title="Category"),
                 alt.Tooltip("low_rating_pct:Q", title="Low-rating share %", format=".2f"),
                 alt.Tooltip("review_count:Q", title="Reviews", format=","),
                 alt.Tooltip("avg_rating:Q", title="Average rating", format=".2f")],
    )
    rule = alt.Chart(pd.DataFrame({"x": [overall]})).mark_rule(color=GRAY, strokeDash=[4, 4], strokeWidth=2).encode(x="x:Q")
    label = alt.Chart(pd.DataFrame({"x": [overall], "t": [f"All categories {overall:.2f}%"]})).mark_text(
        align="left", dx=4, dy=-8, color="#555555").encode(x="x:Q", y=alt.value(0), text="t:N")
    st.altair_chart(themed((bars + rule + label).properties(height=24 * len(cs))), width="stretch")
    st.caption("Small categories (Subscription Boxes has 16,017 reviews) should not be generalized to large ones.")

    st.subheader("Star distribution")
    long = cs.melt(id_vars=["category_name", "review_count"], value_vars=["star_1", "star_2", "star_3", "star_4", "star_5"],
                   var_name="stars", value_name="n")
    long["stars"] = long["stars"].str.replace("star_", "") + "★"
    long["share"] = 100 * long["n"] / long["review_count"]
    chart = alt.Chart(long).mark_bar(stroke="white", strokeWidth=1).encode(
        y=alt.Y("category_name:N", sort=cs.sort_values("low_rating_pct", ascending=False)["category_name"].tolist(), title=None),
        x=alt.X("share:Q", title="Share of reviews (%)", stack="normalize", axis=alt.Axis(format="%")),
        color=alt.Color("stars:N", title="Rating", sort=["1★", "2★", "3★", "4★", "5★"],
                        scale=alt.Scale(domain=["1★", "2★", "3★", "4★", "5★"],
                                        range=["#c2410c", "#f47230", "#d6d6d6", "#93c0f0", "#257de0"])),
        order=alt.Order("stars:N"),
        tooltip=[alt.Tooltip("category_name:N", title="Category"), alt.Tooltip("stars:N", title="Rating"),
                 alt.Tooltip("share:Q", title="Share %", format=".1f"), alt.Tooltip("n:Q", title="Reviews", format=",")],
    )
    st.altair_chart(themed(chart.properties(height=24 * len(cs))), width="stretch")
    with st.expander("Table"):
        st.dataframe(cs.drop(columns=["category_name"]), hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# Trends
# ---------------------------------------------------------------------------
def page_trends():
    st.title("Trends over time")
    cats = sorted(load("category_summary")["category"].tolist())
    f1, f2 = st.columns([3, 1])
    pick = f1.multiselect("Categories (empty = all 33)", cats)
    start = f2.selectbox("From", ["2015-01-01", "2010-01-01", "2005-01-01", "2020-01-01"])
    tr = load("monthly_trend", categories=tuple(pick) or None, start=start)
    tip = [alt.Tooltip("month_start:T", title="Month", format="%b %Y"),
           alt.Tooltip("review_count:Q", title="Reviews", format=","),
           alt.Tooltip("low_rating_pct:Q", title="Low-rating share %", format=".2f")]
    vol = alt.Chart(tr).mark_area(color=BLUE, opacity=0.25, line={"color": BLUE, "strokeWidth": 2}).encode(
        x=alt.X("month_start:T", title=None),
        y=alt.Y("review_count:Q", title="Reviews per month", axis=alt.Axis(format="~s")),
        tooltip=tip,
    )
    share = alt.Chart(tr).mark_line(color=ORANGE, strokeWidth=2).encode(
        x=alt.X("month_start:T", title=None),
        y=alt.Y("low_rating_pct:Q", title="Low-rating share (%)"),
        tooltip=tip,
    )
    st.markdown("**Monthly review volume**")
    st.altair_chart(themed(vol.properties(height=220)), width="stretch")
    st.markdown("**Monthly low-rating share**")
    st.altair_chart(themed(share.properties(height=220)), width="stretch")
    st.caption(
        "September 2023 is excluded as a partial month. Volume falls sharply from April 2023 in many "
        "categories, which is why March 2023 is the demonstration month. Review volume is not sales, and "
        "the overall trend also reflects changes in category mix."
    )


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------
def page_text():
    st.title("What customers say in low vs high ratings")
    st.markdown(
        f"Cell Phones and Accessories, Apr 2022 – Mar 2023. A reproducible sample of "
        f"{TEXT_SAMPLE_PER_GROUP:,} low-rating (1–2★) and {TEXT_SAMPLE_PER_GROUP:,} high-rating (4–5★) reviews, "
        "compared with TF-IDF on two-word phrases."
    )
    sel = ["not work", "not fit", "not charge", "stopped working", "works great", "to install", "good quality"]
    ph = load("phrase_lookup", phrases=sel)
    long = pd.concat([
        ph.assign(group="Low ratings (1–2★)", share=ph["low_pct"], n=ph["low_review_count"]),
        ph.assign(group="High ratings (4–5★)", share=ph["high_pct"], n=ph["high_review_count"]),
    ])
    chart = alt.Chart(long).mark_bar(cornerRadiusEnd=4, height=12).encode(
        y=alt.Y("phrase:N", sort=sel, title=None),
        yOffset=alt.YOffset("group:N", sort=["Low ratings (1–2★)", "High ratings (4–5★)"]),
        x=alt.X("share:Q", title=f"Reviews containing the phrase (% of {TEXT_SAMPLE_PER_GROUP:,} in each group)"),
        color=alt.Color("group:N", title=None, scale=alt.Scale(
            domain=["Low ratings (1–2★)", "High ratings (4–5★)"], range=[ORANGE, BLUE])),
        tooltip=[alt.Tooltip("phrase:N", title="Phrase"), alt.Tooltip("group:N", title="Group"),
                 alt.Tooltip("share:Q", title="% of group", format=".2f"), alt.Tooltip("n:Q", title="Reviews")],
    )
    st.altair_chart(themed(chart.properties(height=360)), width="stretch")
    tops = load("text_phrases", n=15)
    c1, c2 = st.columns(2)
    cols = {"phrase": "Phrase", "low_pct": st.column_config.NumberColumn("% low", format="%.2f"),
            "high_pct": st.column_config.NumberColumn("% high", format="%.2f")}
    c1.markdown("**Most typical of low ratings**")
    c1.dataframe(tops["low"][["phrase", "low_pct", "high_pct"]], hide_index=True, column_config=cols, width="stretch")
    c2.markdown("**Most typical of high ratings**")
    c2.dataframe(tops["high"][["phrase", "low_pct", "high_pct"]], hide_index=True, column_config=cols, width="stretch")
    st.caption(
        "Shares use each group's 3,000 sampled reviews as the denominator. They are not the share of all "
        "complaints, phrases overlap, and meaning depends on context."
    )


# ---------------------------------------------------------------------------
# Verified
# ---------------------------------------------------------------------------
def page_verified():
    st.title("Verified vs unverified reviews (Apr 2022 – Mar 2023)")
    ov = load("verified_overall")
    c = st.columns(2)
    for i, s in enumerate(["Verified", "Unverified"]):
        r = ov[ov["purchase_status"] == s].iloc[0]
        c[i].metric(f"{s} · low-rating share", pct(r.low_rating_pct))
        c[i].caption(f"{int(r.review_count):,} reviews · average {r.avg_rating:.2f}★")
    v = load("verified_summary")
    w = v.pivot(index="category", columns="purchase_status", values="low_rating_pct").reset_index()
    w["category_name"] = nice_cat(w["category"])
    w["gap"] = w["Verified"] - w["Unverified"]
    order = w.sort_values("gap", ascending=False)["category_name"].tolist()
    long = w.melt(id_vars=["category_name", "gap"], value_vars=["Verified", "Unverified"], var_name="status", value_name="share")
    rule = alt.Chart(w).mark_rule(color=GRAY, strokeWidth=2).encode(
        y=alt.Y("category_name:N", sort=order, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X("Unverified:Q", title="Low-rating share (%)"), x2="Verified:Q")
    dots = alt.Chart(long).mark_circle(size=90, opacity=1, stroke="white", strokeWidth=2).encode(
        y=alt.Y("category_name:N", sort=order), x="share:Q",
        color=alt.Color("status:N", title=None, scale=alt.Scale(domain=["Verified", "Unverified"], range=[ORANGE, BLUE])),
        tooltip=[alt.Tooltip("category_name:N", title="Category"), alt.Tooltip("status:N", title="Status"),
                 alt.Tooltip("share:Q", title="Low-rating share %", format=".2f"), alt.Tooltip("gap:Q", title="Gap (pp)", format="+.2f")])
    st.altair_chart(themed((rule + dots).properties(height=24 * len(w))), width="stretch")
    st.caption(
        f"Verified reviews have the higher low-rating share in {int((w['gap'] > 0).sum())} of {len(w)} categories. "
        "This is a descriptive association that may reflect different products, reviewers and timing. "
        "It does not show that verification causes lower ratings or which reviews are authentic."
    )


# ---------------------------------------------------------------------------
# Data quality
# ---------------------------------------------------------------------------
def page_quality():
    st.title("Data quality and reconciliation")
    st.markdown(
        "Raw files: 66 JSONL.gz files (33 categories × reviews + metadata) from the UCSD McAuley Lab "
        "Amazon Reviews 2023 release, landed in Cloud Storage and loaded into Snowflake."
    )
    flow = pd.DataFrame({
        "Layer": ["Bronze (raw)", "Silver (clean)", "Gold (star schema)", "App (serving)"],
        "What happens": [
            "542,733,970 raw JSON rows kept as loaded",
            "507,730,787 reviews − 5,298,108 exact duplicates − 13 invalid ratings = 502,432,666",
            "FACT_REVIEWS, DIM_PRODUCT (SCD2), DIM_CATEGORY, DIM_DATE, FACT_PRODUCT_MONTH",
            "Small aggregates for this dashboard and Claude; checked against Gold",
        ],
    })
    st.table(flow.set_index("Layer"))
    rec = load("reconciliation")
    if rec is not None and len(rec):
        st.subheader("Gold vs App reconciliation")
        passed = int(rec["passed"].astype(str).str.lower().eq("true").sum())
        if passed == len(rec):
            st.success(f"{passed} of {len(rec)} checks passed")
        else:
            st.error(f"{passed} of {len(rec)} checks passed")
        st.dataframe(rec, hide_index=True, width="stretch")

    st.subheader("Missing product price by category")
    pq = load("product_quality").copy()
    pq["category_name"] = nice_cat(pq["category"])
    overall = 100 * pq["missing_price_count"].sum() / pq["product_count"].sum()
    bars = alt.Chart(pq).mark_bar(color=BLUE, cornerRadiusEnd=4, height=14).encode(
        y=alt.Y("category_name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X("missing_price_pct:Q", title="Products with no price (%)", scale=alt.Scale(domain=[0, 100])),
        tooltip=[alt.Tooltip("category_name:N", title="Category"),
                 alt.Tooltip("missing_price_pct:Q", title="Missing price %", format=".1f"),
                 alt.Tooltip("product_count:Q", title="Products", format=",")])
    rule = alt.Chart(pd.DataFrame({"x": [overall]})).mark_rule(color=GRAY, strokeDash=[4, 4], strokeWidth=2).encode(x="x:Q")
    st.altair_chart(themed((bars + rule).properties(height=24 * len(pq))), width="stretch")
    st.caption(
        f"{overall:.1f}% of current products have no price, so price was not used in the warning rule. "
        "Prices and titles are a metadata snapshot, not the values at review time."
    )
    with st.expander("Table"):
        st.dataframe(pq.drop(columns=["category_name"]), hide_index=True, width="stretch")


{
    "Overview": page_overview,
    "Early-warning list": page_warning,
    "Product drill-down": page_product,
    "Categories": page_categories,
    "Trends over time": page_trends,
    "What customers say": page_text,
    "Verified purchases": page_verified,
    "Data quality and reconciliation": page_quality,
}[page]()
