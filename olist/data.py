"""Layer 1 - data loading and cleaning.

Produces two clean tables:
  items  : one row per order item (revenue grain) with order attributes attached
  orders : one row per order that has items (delivery / review / customer grain)
Orders without items (775 rows, mostly unavailable/canceled) are dropped: they have no revenue
and the reference customer/order counts are defined on orders with items.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from .config import FILES, UNCATEGORIZED, DELAY_BUCKETS

DATE_COLS = ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
             "order_delivered_customer_date", "order_estimated_delivery_date"]


def load_raw(data_dir: str) -> dict:
    """Read the six CSVs. Raises FileNotFoundError listing every missing file."""
    base = Path(data_dir)
    missing = [f for f in FILES.values() if not (base / f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing in '{base.resolve()}': {', '.join(missing)}")
    raw = {k: pd.read_csv(base / f) for k, f in FILES.items()}
    for c in DATE_COLS:
        raw["orders"][c] = pd.to_datetime(raw["orders"][c], errors="coerce")
    return raw


def _delay_bucket(delay_days: pd.Series, late: pd.Series) -> pd.Series:
    """On-time vs how many days late (only meaningful inside the delivery set)."""
    bins = [0, 3, 7, 14, np.inf]
    cut = pd.cut(delay_days.where(late), bins=bins, labels=DELAY_BUCKETS[1:])
    return cut.astype("object").where(late, "On-time")


def build_model(raw: dict) -> dict:
    o, it = raw["orders"].copy(), raw["items"].copy()
    cust, prod, tr, rev = raw["customers"], raw["products"], raw["translation"], raw["reviews"]

    # --- order grain -------------------------------------------------------------
    o = o[o["order_id"].isin(it["order_id"])].merge(
        cust[["customer_id", "customer_unique_id", "customer_state"]], on="customer_id", how="left")
    o = o.rename(columns={"order_purchase_timestamp": "purchase_ts", "order_status": "status",
                          "order_delivered_customer_date": "delivered_ts",
                          "order_estimated_delivery_date": "estimated_ts",
                          "customer_state": "state"})
    o["month"] = o["purchase_ts"].dt.to_period("M").dt.to_timestamp()
    o["in_delivery_set"] = (o["status"] == "delivered") & o["delivered_ts"].notna() & o["estimated_ts"].notna()
    d = o["in_delivery_set"]
    o["delivery_days"] = ((o["delivered_ts"] - o["purchase_ts"]).dt.total_seconds() / 86400).where(d)
    o["delay_days"] = ((o["delivered_ts"] - o["estimated_ts"]).dt.total_seconds() / 86400).where(d)
    o["is_late"] = d & (o["delivered_ts"] > o["estimated_ts"])
    o["delivery_status"] = np.where(~d, "Not analysed", np.where(o["is_late"], "Late", "On-time"))
    o["delay_bucket"] = _delay_bucket(o["delay_days"], o["is_late"]).where(d)
    # Reviews can repeat per order (~1%): average them to keep one row per order.
    o = o.merge(rev.groupby("order_id")["review_score"].mean().rename("review_score"),
                on="order_id", how="left")
    # Order index within customer (0 = first order) -> used for repeat/cohort logic.
    o = o.sort_values(["customer_unique_id", "purchase_ts", "order_id"])
    o["order_rank"] = o.groupby("customer_unique_id").cumcount()
    o = o[["order_id", "customer_unique_id", "state", "status", "purchase_ts", "month",
           "in_delivery_set", "delivery_days", "delay_days", "is_late", "delivery_status",
           "delay_bucket", "review_score", "order_rank"]]

    # --- item grain --------------------------------------------------------------
    p = prod[["product_id", "product_category_name"]].merge(tr, on="product_category_name", how="left")
    p["category"] = p["product_category_name_english"]
    it = it.merge(p[["product_id", "category"]], on="product_id", how="left")
    it["category"] = it["category"].fillna(UNCATEGORIZED)
    it = it.merge(o[["order_id", "customer_unique_id", "state", "status", "month", "delivery_status"]],
                  on="order_id", how="left")

    # First-purchase category per customer (category of the priciest item in the first order).
    first = o[o["order_rank"] == 0][["order_id", "customer_unique_id"]]
    top_item = (it.sort_values("price", ascending=False).drop_duplicates("order_id")[["order_id", "category"]])
    o = o.merge(top_item.rename(columns={"category": "primary_category"}), on="order_id", how="left")
    first_cat = first.merge(top_item, on="order_id").rename(columns={"category": "first_category"})
    o = o.merge(first_cat[["customer_unique_id", "first_category"]], on="customer_unique_id", how="left")

    quality = {"uncategorized_rows": int((it["category"] == UNCATEGORIZED).sum()),
               "non_delivered_orders": int((~o["in_delivery_set"]).sum()),
               "orders_without_review": int(o["review_score"].isna().sum())}
    return {"orders": o.reset_index(drop=True), "items": it, "quality": quality}


def load_model(data_dir: str) -> dict:
    return build_model(load_raw(data_dir))
