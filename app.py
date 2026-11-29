"""Layer 5 - Streamlit UI.  Run:  streamlit run app.py   (data folder: ./data or $OLIST_DATA_DIR)"""
import numpy as np
import pandas as pd
import streamlit as st
from olist import config as C, metrics as M, charts as G, insights as I
from olist.data import load_model

st.set_page_config(page_title="Olist Sales & Customer Analytics", page_icon="📊", layout="wide")
ss = st.session_state
PLOT_CFG = {"displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 2, "filename": "olist_chart"}}


@st.cache_resource(show_spinner="Loading and cleaning data...")
def get_model(data_dir: str) -> dict:
    m = load_model(data_dir)
    m["validation"] = M.validate(m)
    return m


def esc(t: str) -> str:   # st.markdown/caption would treat "R$ ... R$" as LaTeX
    return t.replace("$", "\\$")


# ------------------------------------------------------------------ data + state
with st.sidebar.expander("Data folder", expanded=False):
    data_dir = st.text_input("Folder with the 6 Olist CSVs", C.DATA_DIR)
try:
    model = get_model(data_dir)
except FileNotFoundError as e:
    st.error(f"{e}\n\nPut the CSVs in that folder or set OLIST_DATA_DIR, then reload.")
    st.stop()

items_all, orders_all = model["items"], model["orders"]
months = list(pd.to_datetime(sorted(items_all["month"].unique())))
states = sorted(items_all["state"].dropna().unique())
cats = sorted(items_all["category"].dropna().unique())
STATUSES = sorted(items_all["status"].dropna().unique())
defaults = {"months": (months[0], months[-1]), "states": [], "categories": [], "statuses": [],
            "delivery": ["On-time", "Late"], "rc": 0, "xf_state": None, "xf_category": None, "xf_month": None}
for k_, v_ in defaults.items(): ss.setdefault(k_, v_)


def reset_all():
    for k_, v_ in defaults.items():
        if k_ != "rc": ss[k_] = v_
    ss.rc += 1


def clear_xf(name):
    ss[name] = None; ss.rc += 1


# ------------------------------------------------------------------ sidebar filters
st.sidebar.title("Filters")
st.sidebar.select_slider("Date range (month)", options=months, key="months", format_func=lambda m: f"{m:%b %Y}")
st.sidebar.multiselect("Customer state", states, key="states", placeholder="All states")
st.sidebar.multiselect("Product category", cats, key="categories", placeholder="All categories")
st.sidebar.multiselect("Order status", STATUSES, key="statuses", placeholder="All statuses")
st.sidebar.multiselect("Delivery status", ["On-time", "Late"], key="delivery")
st.sidebar.divider()
metric = st.sidebar.radio("Trend metric", ["revenue", "orders", "aov"], horizontal=True,
                          format_func=lambda m: {"revenue": "Revenue", "orders": "Orders", "aov": "AOV"}[m])
pct_view = st.sidebar.radio("Bar charts show", ["Absolute (R$)", "% of total"], horizontal=True) == "% of total"
incl_partial = st.sidebar.toggle("Include partial months in trends", value=False,
                                 help="Sep-Dec 2016 and Sep-Oct 2018 are nearly empty and distort growth.")
st.sidebar.button("Reset filters", on_click=reset_all, width="stretch")

rng = tuple(ss.months) if isinstance(ss.months, (tuple, list)) and len(ss.months) == 2 else (months[0], months[-1])
f = M.Filters(start=rng[0], end=rng[1], states=tuple(ss.states), categories=tuple(ss.categories),
              statuses=tuple(ss.statuses), delivery=tuple(ss.delivery) or ("On-time", "Late"),
              xf_state=ss.xf_state, xf_category=ss.xf_category, xf_month=ss.xf_month)
items, orders = M.apply_filters(model, f)

# ------------------------------------------------------------------ header
st.title("E-commerce Sales & Customer Analytics")
val = model["validation"]; bad = val[~val["OK"]]
if len(bad):
    with st.expander(f"⚠️ Data validation: {len(bad)} of {len(val)} reference checks differ from the validated values", expanded=False):
        st.dataframe(val, hide_index=True, width="stretch")
else:
    st.caption(f"✅ Data validation: all {len(val)} reference checks pass.")

chips = []
if rng != defaults["months"]: chips.append(f"{rng[0]:%b %Y} to {rng[1]:%b %Y}")
for lbl, sel in (("State", ss.states), ("Category", ss.categories), ("Status", ss.statuses)):
    if sel: chips.append(f"{lbl}: {', '.join(map(str, sel[:3]))}{'...' if len(sel) > 3 else ''}")
if set(f.delivery) != {"On-time", "Late"}: chips.append("Delivery: " + ", ".join(f.delivery))
badge = "".join(f"<span style='background:{C.LIGHT};color:{C.DARK};border-radius:12px;padding:3px 10px;margin-right:6px;font-size:12px'>{c}</span>" for c in chips)
st.html(f"<div>{'<b>Active filters:</b> ' + badge if chips else '<span style=\"color:#6b7785;font-size:12px\">No filters active (all data)</span>'}</div>")
xf_cols = [(n, lbl, v) for n, lbl, v in (("xf_category", "Category", ss.xf_category), ("xf_state", "State", ss.xf_state),
           ("xf_month", "Month", None if ss.xf_month is None else f"{ss.xf_month:%b %Y}")) if v is not None]
if xf_cols:
    cc = st.columns(len(xf_cols) + 3)
    for c_, (n, lbl, v) in zip(cc, xf_cols):
        c_.button(f"✕ {lbl}: {v}", key=f"clr_{n}", on_click=clear_xf, args=(n,))
if items.empty:
    st.warning("No data for this selection. Widen the date range or press Reset filters.")
    st.stop()

# ------------------------------------------------------------------ shared calculations
k = M.kpis(items, orders)
i_m, o_m = M.apply_filters(model, f, skip=("month",))
ms_trend = M.monthly_series(i_m, o_m, incl_partial)
ms_k = M.monthly_series(items, orders, False)

KPI_SPECS = [  # label, key, formatter, delta kind, delta colour
    ("Revenue", "revenue", G.brl, "pct", "normal"), ("Orders", "orders", lambda v: f"{v:,.0f}", "pct", "normal"),
    ("Items sold", "items", lambda v: f"{v:,.0f}", "pct", "normal"), ("Avg order value", "aov", lambda v: f"R$ {v:,.2f}", "pct", "normal"),
    ("Repeat rate", "repeat_rate", lambda v: f"{v:.2f}%", "pp", "normal"),
    ("Avg delivery days", "avg_delivery_days", lambda v: f"{v:.1f} days", "abs", "inverse"),
    ("On-time %", "on_time_pct", lambda v: f"{v:.1f}%", "pp", "normal"), ("Avg review", "avg_review", lambda v: f"{v:.2f} / 5", "abs", "normal")]


def delta_txt(kind, cur, prev):
    if pd.isna(cur) or pd.isna(prev) or (kind == "pct" and prev == 0): return None
    return f"{(cur / prev - 1) * 100:+.1f}%" if kind == "pct" else f"{cur - prev:+.2f}" + (" pts" if kind == "pp" else "")


p_items, p_orders = M.apply_filters(model, M.shift_back(f))
use_prev = len(p_orders) >= 200
pk = M.kpis(p_items, p_orders) if use_prev else None
if use_prev: basis = "vs previous period of the same length"
elif len(ms_k) >= 2: basis = f"{ms_k.index[-1]:%b %Y} vs {ms_k.index[-2]:%b %Y} (latest full month vs the month before)"
else: basis = "no comparison period available"

for row in (KPI_SPECS[:4], KPI_SPECS[4:]):
    for col, (lbl, key, fmt, kind, dcol) in zip(st.columns(4), row):
        cur = k[key]
        prev = pk[key] if use_prev else (ms_k[key].iloc[-2] if len(ms_k) >= 2 and key in ms_k else np.nan)
        now = cur if use_prev else (ms_k[key].iloc[-1] if len(ms_k) >= 2 and key in ms_k else cur)
        d = delta_txt(kind, now, prev)
        with col:
            st.metric(lbl, "n/a" if pd.isna(cur) else fmt(cur), d, delta_color=dcol if d else "off")
            if key in ms_k and ms_k[key].notna().sum() > 1:
                st.plotly_chart(G.sparkline(ms_k[key].dropna(), C.BAD if dcol == "inverse" else C.GOOD), key=f"sp_{key}_{ss.rc}",
                                config={"displayModeBar": False}, width="stretch")
st.caption(esc(f"Deltas: {basis}. Revenue excludes freight (R$ {k['freight']:,.0f} tracked separately). {C.SOURCE_NOTE}."))


# ------------------------------------------------------------------ helpers
def show(fig, key, select=False, note=None):
    """Render a figure with PNG download (camera icon), caption and optional click-to-filter."""
    if fig is None:
        st.info("No data for this selection."); return None
    kw = dict(width="stretch", config=PLOT_CFG, key=f"{key}-{ss.rc}")
    pt = None
    if select:
        ev = st.plotly_chart(fig, on_select="rerun", selection_mode="points", **kw)
        pts = ((ev or {}).get("selection") or {}).get("points") or []
        pt = pts[0] if pts else None
    else:
        st.plotly_chart(fig, **kw)
    st.caption(esc((note + " " if note else "") + C.SOURCE_NOTE))
    return pt


def set_xf(name, value):
    if value is not None and ss[name] != value:
        ss[name] = value; st.rerun()


def card(title, ins):
    st.html(f"<div style='background:#F3F8F8;border-left:5px solid {C.GOOD};padding:12px 16px;border-radius:6px;margin:6px 0 14px'>"
            f"<b>💡 {title}</b><br>{ins['what']} {ins['so_what']} <b>Action:</b> {ins['do']}</div>")


def big_number(label, value, sub, color):
    st.html(f"<div style='text-align:center;padding:26px 8px;border:1px solid {C.LIGHT};border-radius:8px'>"
            f"<div style='font-size:13px;color:#6b7785'>{label}</div><div style='font-size:46px;font-weight:700;color:{color}'>{value}</div>"
            f"<div style='font-size:12px;color:#6b7785'>{sub}</div></div>")


d_set = M.delivery_set(orders)
cat_main = M.category_table(items)
by_state_main = M.delivery_by(items, orders, "state")
by_seller = M.delivery_by(items, orders, "seller_id", C.MIN_SELLER_ORDERS)
opp = I.opportunity_sizing(items, orders, k)
rev_delta = delta_txt("pct", k["revenue"], pk["revenue"]) + " vs prior period" if use_prev and delta_txt("pct", k["revenue"], pk["revenue"]) else ""

t1, t2, t3, t4, t5 = st.tabs(["1 · Sales performance", "2 · Customer behaviour", "3 · Delivery performance",
                              "4 · Satisfaction vs delivery", "5 · Insights & actions"])

# ------------------------------------------------------------------ page 1
with t1:
    card("Sales insight", I.revenue_insight(k, rev_delta, ms_trend if not ms_trend.empty else ms_k, cat_main))
    a, b = st.columns([2, 1])
    with a:
        pt = show(G.monthly_trend(ms_trend, metric, ss.xf_month), "trend", True,
                  "Click a month to filter every page. Sep-Dec 2016 and Sep-Oct 2018 are partial months and hidden by default (sidebar toggle).")
        if pt: set_xf("xf_month", pd.Timestamp(pt["x"]))
    with b:
        show(G.growth_bars(ms_trend), "growth", note="Months after a partial/empty month are not shown (no growth rate).")
    a, b = st.columns([1, 1])
    i_c, o_c = M.apply_filters(model, f, skip=("category",))
    cat_all = M.category_table(i_c)
    with a:
        n = st.slider("Top N categories", 5, 20, 10)
        pt = show(G.top_categories(cat_all, n, pct_view, ss.xf_category), "topcat", True, "Click a bar to filter by category.")
        if pt: set_xf("xf_category", pt["y"])
    with b:
        st.write("")
        show(G.category_scatter(cat_all, 100 if len(o_c) > 20000 else 20), "scatter", note="Bubble size = revenue.")
    i_s, o_s = M.apply_filters(model, f, skip=("state",))
    a, _ = st.columns([1, 1])
    with a:
        pt = show(G.state_bar(M.state_sales(i_s), 12, ss.xf_state, pct_view), "statebar", True, "Click a bar to filter by state.")
        if pt: set_xf("xf_state", pt["y"])

# ------------------------------------------------------------------ page 2
with t2:
    card("Retention insight", I.retention_insight(k))
    seg = M.segments(orders)
    a, b = st.columns([1, 1])
    with a: show(G.segment_donut(seg), "seg", note="Customers = unique people (customer_unique_id), not per-order IDs.")
    with b:
        big_number("Repeat purchase rate", f"{k['repeat_rate']:.2f}%" if k["customers"] else "n/a",
                   f"{k['repeat_customers']:,} of {k['customers']:,} customers ordered more than once", C.BAD if k["repeat_rate"] < 5 else C.GOOD)
        st.caption(esc("Benchmark framing: online retailers often report roughly 20-30% repeat customers (rule of thumb, varies by category). "
                       "This dataset covers only ~2 years, which may understate true retention."))
    thr = 300 if k["customers"] > 50000 else 40
    a, b = st.columns(2)
    with a:
        order_pick = st.radio("First-purchase categories", ["Best retention", "Worst retention"], horizontal=True)
        show(G.repeat_bars(M.repeat_by(orders, "first_category", thr), f"{order_pick} by first-purchase category (min {thr} customers)",
                           "First-purchase category", order_pick == "Best retention"), "rep_cat")
    with b:
        st.write(""); st.write("")
        show(G.repeat_bars(M.repeat_by(orders, "state", thr), f"Repeat rate by customer state (min {thr} customers)", "Customer state", True), "rep_state")
    show(G.cohort_heatmap(M.cohort_retention(orders, incl_partial)), "cohort",
         note=f"Cohorts under {C.MIN_COHORT_SIZE} customers are hidden. Values are % of the cohort who ordered again in that month.")

# ------------------------------------------------------------------ page 3
with t3:
    card("Delivery insight", I.delivery_insight(k, by_state_main))
    if not k["delivered"]:
        st.info("No delivered orders in this selection.")
    else:
        a, b = st.columns([1, 2])
        with a:
            show(G.ontime_donut(k), "ontime", note="Delivery set = delivered orders with delivery and estimated dates.")
        with b:
            show(G.delivery_hist(d_set), "hist")
        i_d, o_d = M.apply_filters(model, f, skip=("state",))
        a, b = st.columns(2)
        with a:
            pt = show(G.late_by_state(M.delivery_by(i_d, o_d, "state", 30)), "late_state", True, "Click a bar to filter by state. States with 30+ orders.")
            if pt: set_xf("xf_state", pt["y"])
        with b: show(G.late_trend(ms_trend), "late_trend", note="Red dots = months more than 1 standard deviation above average.")
        a, b = st.columns(2)
        with a: show(G.late_ranked(M.delivery_by(items, orders, "category", 100 if len(orders) > 20000 else 20),
                                   "Categories with the highest late-delivery rate", "Category"), "late_cat", note="Min 100 orders.")
        with b: show(G.late_ranked(by_seller, f"Worst sellers: up to {by_seller['late_pct'].max():.0f}% of their orders arrive late" if len(by_seller) else "Worst sellers",
                                   "Seller ID (truncated)"), "late_seller", note=f"Min {C.MIN_SELLER_ORDERS} orders per seller.")

# ------------------------------------------------------------------ page 4
with t4:
    card("Satisfaction insight", I.satisfaction_insight(k, orders))
    a, b = st.columns([1, 1])
    with a: show(G.hero_review(k), "hero", note="Association only: late orders may also differ by product, seller or region.")
    with b: show(G.review_dist(M.review_distribution(orders)), "dist")
    a, b = st.columns(2)
    with a: show(G.review_bucket(M.review_by_bucket(orders)), "bucket", note="Dose-response: reviews fall as delay grows.")
    with b:
        dim = st.radio("Compare by", ["state", "category"], horizontal=True, format_func=str.title)
        show(G.late_vs_review(M.delivery_by(items, orders, dim, 100), dim.title()), "late_vs_review", note="Bubble size = orders; dashed line = linear trend.")

# ------------------------------------------------------------------ page 5
with t5:
    st.subheader("Insights & actions")
    c1, c2 = st.columns(2)
    with c1:
        card("Revenue", I.revenue_insight(k, rev_delta, ms_trend if not ms_trend.empty else ms_k, cat_main)); card("Retention", I.retention_insight(k))
    with c2:
        card("Delivery", I.delivery_insight(k, by_state_main)); card("Satisfaction", I.satisfaction_insight(k, orders))
    st.markdown("#### Opportunity sizing")
    m1, m2, m3 = st.columns(3)
    m1.metric("Revenue on late orders", G.brl(opp["late_revenue"]), f"{opp['late_share_rev']:.1f}% of revenue" if pd.notna(opp["late_share_rev"]) else None, delta_color="off")
    m2.metric("Upside of +1 pt repeat rate", G.brl(opp["repeat_value"]), f"≈ {opp['repeat_orders']:,.0f} extra orders", delta_color="off")
    m3.metric("Avg review if no late orders", f"{k['avg_review'] + (opp['review_uplift'] if pd.notna(opp['review_uplift']) else 0):.2f}",
              f"+{opp['review_uplift']:.2f} vs now" if pd.notna(opp["review_uplift"]) else None, delta_color="off")
    st.caption("Exposure, not forecast: assumes each extra repeat customer places one more order at the current AOV, and that late orders would score like on-time ones (an optimistic upper bound).")
    st.markdown("#### Top 5 problems and opportunities")
    sev_col = {"High": C.BAD, "Medium": "#E0A030", "Low": C.NEUTRAL}
    for n_, p in enumerate(I.top_problems(k, ms_k, cat_main, by_state_main, by_seller, opp), 1):
        st.html(f"<div style='border:1px solid {C.LIGHT};border-radius:8px;padding:10px 14px;margin-bottom:8px'>"
                f"<span style='background:{sev_col[p['severity']]};color:white;border-radius:10px;padding:2px 10px;font-size:12px'>{p['severity']}</span> "
                f"<span style='color:#6b7785;font-size:12px'>{p['kind']}</span> <b>{n_}. {p['title']}</b><br>"
                f"{p['evidence']}<br><b>Do:</b> {p['action']}</div>")
    st.markdown("#### Data quality notes")
    q = model["quality"]
    st.markdown(esc(f"- {q['uncategorized_rows']:,} sales rows have no category (missing translation) and are labelled **Uncategorized**.\n"
                    f"- {q['non_delivered_orders']:,} orders are not in the delivery set (shipped, canceled, unavailable...). Delivery metrics exclude them; revenue includes all statuses (use the status filter).\n"
                    f"- {q['orders_without_review']:,} orders have no review. Orders with several reviews use their average.\n"
                    "- Sep-Dec 2016 and Sep-Oct 2018 are partial months. Peak is Nov 2017 (likely Black Friday); 2018 plateaus, so do not read it as growth.\n"
                    "- Observational data over ~2 years; no cost or margin data, so revenue is not profit."))
    st.markdown("#### Download")
    sig = str(f)
    if st.button("Prepare filtered data (CSV)"):
        ss.csv = (sig, items.merge(orders[["order_id", "delivery_days", "delay_days", "review_score"]], on="order_id", how="left").to_csv(index=False).encode())
    if ss.get("csv") and ss.csv[0] == sig:
        st.download_button("⬇ Download filtered data", ss.csv[1], "olist_filtered.csv", "text/csv")
    st.caption("Charts: use the camera icon in each chart's toolbar to download a PNG.")
