"""Layer 2 - filters and metric functions. Pure pandas: no Streamlit, no plotting.

Every function takes the *already filtered* `items` (order-item grain) and `orders` (order grain).
Metric definitions follow the brief exactly (revenue excludes freight, repeat rate by
customer_unique_id, delivery set = delivered with both dates, on-time = delivered <= estimated).
"""
from dataclasses import dataclass, field, replace
from typing import Optional
import numpy as np
import pandas as pd
from .config import (PARTIAL_MONTHS, REFERENCE, REFERENCE_TOP_CATEGORIES, DELAY_BUCKETS,
                     MIN_COHORT_SIZE)

# ----------------------------------------------------------------------------- filters
@dataclass(frozen=True)
class Filters:
    start: pd.Timestamp
    end: pd.Timestamp
    states: tuple = ()
    categories: tuple = ()
    statuses: tuple = ()
    delivery: tuple = ("On-time", "Late")
    xf_state: Optional[str] = None       # cross-filters set by clicking charts
    xf_category: Optional[str] = None
    xf_month: Optional[pd.Timestamp] = None


def apply_filters(model: dict, f: Filters, skip: tuple = ()):
    """Return (items, orders). `skip` names cross-filter dimensions a chart must ignore so a
    clicked bar does not erase its own siblings ('state', 'category', 'month').
    Orders are filtered on their own columns, so orders without items (no revenue) still count
    for customers/retention; a category filter restricts orders to those with matching items."""
    it, od = model["items"], model["orders"]
    def mask(df, with_category):
        m = pd.Series(True, index=df.index)
        if f.xf_month is not None and "month" not in skip: m &= df["month"] == f.xf_month
        elif "month" not in skip: m &= df["month"].between(f.start, f.end)
        if f.states: m &= df["state"].isin(f.states)
        if f.xf_state is not None and "state" not in skip: m &= df["state"] == f.xf_state
        if with_category:
            if f.categories: m &= df["category"].isin(f.categories)
            if f.xf_category is not None and "category" not in skip: m &= df["category"] == f.xf_category
        if f.statuses: m &= df["status"].isin(f.statuses)
        if set(f.delivery) != {"On-time", "Late"}: m &= df["delivery_status"].isin(f.delivery)
        return m
    items = it[mask(it, True)]
    by_cat = bool(f.categories) or (f.xf_category is not None and "category" not in skip)
    orders = od[od["order_id"].isin(items["order_id"].unique())] if by_cat else od[mask(od, False)]
    return items, orders


def shift_back(f: Filters) -> Filters:
    """Same-length window immediately before the selected one (for KPI deltas)."""
    if f.xf_month is not None:
        s = e = f.xf_month - pd.DateOffset(months=1)
        return replace(f, start=s, end=e, xf_month=None)
    n = (f.end.year - f.start.year) * 12 + f.end.month - f.start.month + 1
    return replace(f, start=f.start - pd.DateOffset(months=n), end=f.start - pd.DateOffset(months=1))

# ----------------------------------------------------------------------------- core KPIs
def delivery_set(orders: pd.DataFrame) -> pd.DataFrame:
    return orders[orders["in_delivery_set"]]


def customer_table(orders: pd.DataFrame) -> pd.DataFrame:
    """One row per real customer (customer_unique_id) with their number of distinct orders."""
    return orders.groupby("customer_unique_id").agg(
        n_orders=("order_id", "nunique"), first_category=("first_category", "first"),
        state=("state", "first"))


def segments(orders: pd.DataFrame) -> pd.Series:
    n = customer_table(orders)["n_orders"]
    return pd.Series({"One-time": int((n == 1).sum()), "Two-time": int((n == 2).sum()),
                      "3+ orders": int((n >= 3).sum())})


def kpis(items: pd.DataFrame, orders: pd.DataFrame) -> dict:
    """All headline numbers for the current selection (NaN when undefined)."""
    d = delivery_set(orders)
    rev, n_orders = items["price"].sum(), items["order_id"].nunique()
    seg = segments(orders); customers = int(seg.sum())
    on, late = d[~d["is_late"]], d[d["is_late"]]
    return {
        "revenue": rev, "freight": items["freight_value"].sum(), "orders": n_orders,
        "items": len(items), "aov": rev / n_orders if n_orders else np.nan,
        "customers": customers, "repeat_customers": int(seg["Two-time"] + seg["3+ orders"]),
        "repeat_rate": (seg["Two-time"] + seg["3+ orders"]) / customers * 100 if customers else np.nan,
        "seg_one": int(seg["One-time"]), "seg_two": int(seg["Two-time"]), "seg_3p": int(seg["3+ orders"]),
        "delivered": len(d), "avg_delivery_days": d["delivery_days"].mean(),
        "on_time_n": len(on), "late_n": len(late),
        "on_time_pct": len(on) / len(d) * 100 if len(d) else np.nan,
        "late_pct": len(late) / len(d) * 100 if len(d) else np.nan,
        "review_on_time": on["review_score"].mean(), "review_late": late["review_score"].mean(),
        "avg_review": orders["review_score"].mean(),
    }


def monthly_series(items: pd.DataFrame, orders: pd.DataFrame, include_partial: bool = False) -> pd.DataFrame:
    """Calendar-complete monthly table (gaps are zero revenue) with MoM growth.
    Growth is NaN when the prior month is 0 (or partial and partials are hidden)."""
    if items.empty: return pd.DataFrame()
    idx = pd.date_range(items["month"].min(), items["month"].max(), freq="MS")
    g = items.groupby("month").agg(revenue=("price", "sum"), items=("price", "size"),
                                   orders=("order_id", "nunique")).reindex(idx, fill_value=0)
    g["aov"] = (g["revenue"] / g["orders"]).where(g["orders"] > 0)
    d = delivery_set(orders).groupby("month")
    g["avg_delivery_days"] = d["delivery_days"].mean()
    g["on_time_pct"] = d["is_late"].apply(lambda s: (~s).mean() * 100)
    g["late_pct"] = 100 - g["on_time_pct"]
    g["avg_review"] = orders.groupby("month")["review_score"].mean()
    # cumulative repeat rate: customers seen up to month m with a 2nd order / customers seen
    rk = orders.groupby("month")["order_rank"].agg(first=lambda s: (s == 0).sum(), second=lambda s: (s == 1).sum())
    g["repeat_rate"] = (rk["second"].reindex(idx, fill_value=0).cumsum()
                        / rk["first"].reindex(idx, fill_value=0).cumsum() * 100)
    prev = g["revenue"].shift(1)
    growth = (g["revenue"] / prev - 1) * 100
    growth = growth.where(prev > 0).replace([np.inf, -np.inf], np.nan)
    g["mom_growth"] = growth if include_partial else growth.where(~g.index.shift(-1, freq="MS").isin(PARTIAL_MONTHS))
    g["is_partial"] = g.index.isin(PARTIAL_MONTHS)
    return g if include_partial else g[~g["is_partial"]]


def category_table(items: pd.DataFrame) -> pd.DataFrame:
    g = items.groupby("category").agg(revenue=("price", "sum"), orders=("order_id", "nunique"),
                                      items=("price", "size"))
    g["aov"] = g["revenue"] / g["orders"]
    g["share"] = g["revenue"] / g["revenue"].sum() * 100
    return g.sort_values("revenue", ascending=False)


def state_sales(items: pd.DataFrame) -> pd.DataFrame:
    g = items.groupby("state").agg(revenue=("price", "sum"), orders=("order_id", "nunique"))
    g["aov"] = g["revenue"] / g["orders"]; g["share"] = g["revenue"] / g["revenue"].sum() * 100
    return g.sort_values("revenue", ascending=False)

# ----------------------------------------------------------------------------- customers
def repeat_by(orders: pd.DataFrame, col: str, min_customers: int) -> pd.DataFrame:
    """Repeat rate by customer's first-purchase category ('first_category') or state."""
    c = customer_table(orders)
    g = c.groupby(col).agg(customers=("n_orders", "size"), repeat=("n_orders", lambda s: (s > 1).sum()))
    g["repeat_rate"] = g["repeat"] / g["customers"] * 100
    return g[g["customers"] >= min_customers].sort_values("repeat_rate", ascending=False)


def cohort_retention(orders: pd.DataFrame, include_partial: bool, max_k: int = 12) -> pd.DataFrame:
    """% of each first-purchase-month cohort that orders again k months later (k=1..max_k)."""
    if orders.empty: return pd.DataFrame()
    first = orders.groupby("customer_unique_id")["month"].min().rename("cohort")
    o = orders[["customer_unique_id", "month"]].join(first, on="customer_unique_id")
    o["k"] = (o["month"].dt.year - o["cohort"].dt.year) * 12 + o["month"].dt.month - o["cohort"].dt.month
    size = first.value_counts()
    keep = size[size >= MIN_COHORT_SIZE].index
    if not include_partial: keep = keep.difference(PARTIAL_MONTHS)
    act = (o[(o["k"].between(1, max_k)) & o["cohort"].isin(keep)]
           .groupby(["cohort", "k"])["customer_unique_id"].nunique().unstack("k"))
    return act.div(size.reindex(act.index), axis=0).mul(100).reindex(columns=range(1, max_k + 1))

# ----------------------------------------------------------------------------- delivery
def delivery_by(items: pd.DataFrame, orders: pd.DataFrame, col: str, min_orders: int = 1) -> pd.DataFrame:
    """Delivery & satisfaction metrics per state / category / seller_id.
    An order counts once per group value (an order with 2 sellers counts for both)."""
    d = delivery_set(orders)[["order_id", "is_late", "delivery_days", "review_score"]]
    pairs = items[["order_id", col]].drop_duplicates().merge(d, on="order_id")
    g = pairs.groupby(col).agg(orders=("order_id", "size"), late_pct=("is_late", lambda s: s.mean() * 100),
                               avg_days=("delivery_days", "mean"), avg_review=("review_score", "mean"))
    return g[g["orders"] >= min_orders].sort_values("late_pct", ascending=False)

# ----------------------------------------------------------------------------- satisfaction
def review_distribution(orders: pd.DataFrame) -> pd.DataFrame:
    d = delivery_set(orders).dropna(subset=["review_score"])
    d = d.assign(score=d["review_score"].round().astype(int))
    ct = pd.crosstab(d["delivery_status"], d["score"], normalize="index") * 100
    return ct.reindex(columns=[1, 2, 3, 4, 5], fill_value=0)


def review_by_bucket(orders: pd.DataFrame) -> pd.DataFrame:
    d = delivery_set(orders)
    g = d.groupby("delay_bucket")["review_score"].agg(avg="mean", orders="size")
    return g.reindex(DELAY_BUCKETS).dropna(subset=["avg"])


def low_review_share_from_late(orders: pd.DataFrame) -> float:
    """Share of 1-2 star reviews (delivery set) that belong to late orders."""
    d = delivery_set(orders).dropna(subset=["review_score"])
    low = d[d["review_score"] <= 2]
    return low["is_late"].mean() * 100 if len(low) else np.nan

# ----------------------------------------------------------------------------- validation
def validate(model: dict) -> pd.DataFrame:
    """Recompute every reference KPI on the UNFILTERED data and compare."""
    items, orders = model["items"], model["orders"]
    k = kpis(items, orders)
    got = {"Revenue (R$)": k["revenue"], "Freight (R$)": k["freight"], "Orders": k["orders"],
           "Items sold": k["items"], "AOV (R$)": k["aov"], "Customers": k["customers"],
           "Repeat customers": k["repeat_customers"], "Repeat rate (%)": k["repeat_rate"],
           "One-time customers": k["seg_one"], "Two-time customers": k["seg_two"],
           "3+ customers": k["seg_3p"], "Delivered orders analysed": k["delivered"],
           "Avg delivery days": k["avg_delivery_days"], "On-time (%)": k["on_time_pct"],
           "On-time orders": k["on_time_n"], "Late orders": k["late_n"], "Late (%)": k["late_pct"],
           "Avg review on-time": k["review_on_time"], "Avg review late": k["review_late"]}
    rows = [{"Metric": m, "Reference": ref, "Computed": round(float(got[m]), 2),
             "OK": abs(got[m] - ref) <= tol} for m, (ref, tol) in REFERENCE.items()]
    top = category_table(items[items["category"] != "Uncategorized"]).head(10)["revenue"] / 1e6
    for cat, ref in REFERENCE_TOP_CATEGORIES.items():
        v = round(float(top.get(cat, np.nan)), 2)
        rows.append({"Metric": f"Revenue {cat} (R$ M)", "Reference": ref, "Computed": v,
                     "OK": bool(abs(v - ref) <= 0.011)})
    return pd.DataFrame(rows)
