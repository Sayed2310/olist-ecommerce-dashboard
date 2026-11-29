"""Constants: palette, file names, partial months and the validated reference values."""
import os
import pandas as pd

DATA_DIR = os.environ.get("OLIST_DATA_DIR", "data")
FILES = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "products": "olist_products_dataset.csv",
    "translation": "product_category_name_translation.csv",
    "customers": "olist_customers_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
}
SOURCE_NOTE = "Source: Olist Brazilian E-commerce public dataset, Sep 2016 - Oct 2018 (filtered view)"

# Colour-blind-safe palette: blue-green = good, red-orange = bad, greys = neutral.
GOOD, BAD, NEUTRAL, DARK, LIGHT = "#0F8B8D", "#E4572E", "#9AA5B1", "#1F2D3D", "#E6EAEE"
SEQ_SCALE = ["#E6F4F4", "#0F8B8D"]

# Months with near-empty data (Sep-Dec 2016, Sep-Oct 2018). Excluded from trend charts by default.
PARTIAL_MONTHS = pd.to_datetime(
    ["2016-09-01", "2016-10-01", "2016-11-01", "2016-12-01", "2018-09-01", "2018-10-01"])
UNCATEGORIZED = "Uncategorized"
MIN_SELLER_ORDERS = 50          # minimum orders for the "worst sellers" ranking
MIN_CATEGORY_ORDERS_AOV = 100   # minimum orders for highest-AOV ranking
MIN_COHORT_SIZE = 300           # smallest cohort shown in the heatmap
MIN_GROUP_CUSTOMERS = 300       # smallest group in repeat-rate-by-category/state charts
DELAY_BUCKETS = ["On-time", "1-3 days late", "4-7 days late", "8-14 days late", "15+ days late"]

# Reference values the dashboard must reproduce (name: (value, absolute tolerance)).
REFERENCE = {
    "Revenue (R$)": (13_591_643.70, 1.0), "Freight (R$)": (2_251_909.54, 1.0),
    "Orders": (98_666, 0), "Items sold": (112_650, 0), "AOV (R$)": (137.75, 0.01),
    "Customers": (96_096, 0), "Repeat customers": (2_997, 0), "Repeat rate (%)": (3.12, 0.01),
    "One-time customers": (93_099, 0), "Two-time customers": (2_745, 0), "3+ customers": (252, 0),
    "Delivered orders analysed": (96_470, 0), "Avg delivery days": (12.56, 0.01),
    "On-time (%)": (91.89, 0.01), "On-time orders": (88_644, 0), "Late orders": (7_826, 0),
    "Late (%)": (8.11, 0.01), "Avg review on-time": (4.29, 0.02), "Avg review late": (2.57, 0.02),
}
REFERENCE_TOP_CATEGORIES = {   # R$ millions, 2 decimals
    "health_beauty": 1.26, "watches_gifts": 1.21, "bed_bath_table": 1.04, "sports_leisure": 0.99,
    "computers_accessories": 0.91, "furniture_decor": 0.73, "cool_stuff": 0.64,
    "housewares": 0.63, "auto": 0.59, "garden_tools": 0.49}
