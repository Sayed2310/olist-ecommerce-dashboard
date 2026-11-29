# Olist E-commerce Sales & Customer Analytics (Streamlit + Plotly)

![KPI overview](01-kpi-overview.png)
![Sales performance](02-sales-performance.png)
![Delivery performance](03-delivery-performance.png)
![Satisfaction vs delivery](04-satisfaction-vs-delivery.png)
![Insights and actions](05-insights-actions.png)

## Key findings
- Revenue of R$ 13.59M across 98,666 orders (AOV R$ 137.75). It peaked in Nov 2017 and has been flat through 2018.
- Only 3.12% of customers ordered more than once, so retention is the biggest growth opportunity.
- 8.1% of deliveries arrive late, and late orders average 2.57 stars vs 4.29 for on-time ones.
- The top 3 categories (health_beauty, watches_gifts, bed_bath_table) bring about 26% of revenue.

## Data
Download the Olist Brazilian E-Commerce dataset from Kaggle and place the CSVs in a `data/` folder.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
## Data
Put the six Olist CSVs in `./data/` (or set `OLIST_DATA_DIR=/path/to/csvs`, or change the folder in the sidebar):
`olist_orders_dataset.csv`, `olist_order_items_dataset.csv`, `olist_products_dataset.csv`,
`product_category_name_translation.csv`, `olist_customers_dataset.csv`, `olist_order_reviews_dataset.csv`.
## Run
```bash
streamlit run app.py
```
The cleaned dataset is cached on first load. On every load the app recomputes the reference KPIs and shows a
**Data validation** warning if any differs (`olist/config.py: REFERENCE`).

## Layout
| File | Role |
|---|---|
| `olist/config.py` | palette, partial months, reference values |
| `olist/data.py` | load + clean + join (items and orders tables) |
| `olist/metrics.py` | filters, KPIs, aggregates, validation |
| `olist/charts.py` | Plotly figures (titles state the takeaway) |
| `olist/insights.py` | auto-generated insights, opportunity sizing, top-5 list |
| `app.py` | UI: filters, KPI strip, 5 pages, downloads |

## How to read this dashboard (for managers)
1. **KPI strip**: eight numbers for the current filters; arrows compare with the previous period, grey line = monthly trend.
2. **Sales**: is revenue growing? Peak was Nov 2017; 2018 is flat. Click a month, category or state to filter every page.
3. **Customers**: most buy once. The cohort heatmap shows how few return.
4. **Delivery**: red = late. Look for the states and sellers with the highest late %.
5. **Satisfaction**: late orders get far lower reviews (association, not proven cause).
6. **Insights & actions**: plain-language findings, sizing of the prize, and the top 5 issues ranked High/Medium/Low.
Chips under the title show active filters; "Reset filters" clears everything. Use the camera icon on a chart for a PNG, and "Prepare filtered data" on page 5 for a CSV.

## Assumptions and limitations
- Revenue = sum of item price (freight excluded). Orders without items are dropped. Orders with several reviews use their average score.
- Filters change the definition of "repeat": a customer counts as repeat only if they have 2+ orders **inside the selection**.
- Sep-Dec 2016 and Sep-Oct 2018 are partial months (hidden in trends by default).
- Observational data, ~2-year window, no cost or margin data (revenue is not profit). The repeat-rate benchmark is a rule of thumb.
- The "revenue at risk" and "+1 pt repeat" numbers are exposure estimates, not forecasts.

## Next-step analyses
RFM customer segmentation; seller scorecards (late %, reviews, revenue); delivery-time prediction to set realistic promised dates.
