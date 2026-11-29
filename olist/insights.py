"""Layer 4 - insight engine. All text is computed from the CURRENT filtered data (nothing hard-coded).
Each insight = finding + evidence -> business implication -> recommended action (1-3 sentences)."""
import numpy as np
import pandas as pd
from .charts import brl
from . import metrics as M

SEV_RANK = {"High": 0, "Medium": 1, "Low": 2}
EMPTY = {"what": "No data for this selection.", "so_what": "", "do": ""}


def _n(v):  # safe number check
    return v is not None and not (isinstance(v, float) and np.isnan(v))


def revenue_insight(k, delta_txt, ms, cat):
    if not k["orders"] or ms.empty: return EMPTY
    best = ms["revenue"].idxmax(); top3 = cat["share"].head(3).sum()
    names = ", ".join(cat.index[:3])
    risk = "a concentration risk" if top3 >= 35 else "reasonably diversified"
    last3, prev3 = ms["revenue"].tail(3).mean(), ms["revenue"].iloc[-6:-3].mean() if len(ms) >= 6 else np.nan
    trend = ("flat to slightly up" if abs(last3 / prev3 - 1) < 0.05 else "growing" if last3 > prev3 else "shrinking") if _n(prev3) and prev3 else "n/a"
    return {"what": f"Revenue is {brl(k['revenue'])}{' (' + delta_txt + ')' if delta_txt else ''}; the best month was "
                    f"{best:%b %Y} ({brl(ms.loc[best, 'revenue'])}) and the last 3 months are {trend} versus the 3 before. "
                    f"The top 3 categories ({names}) make up {top3:.0f}% of revenue.",
            "so_what": f"Sales depend on a few categories, which is {risk}." if top3 >= 35 else
                       f"Sales are {risk}, so no single category can sink the month.",
            "do": "Plan promotions around the peak-season pattern and grow the second tier of categories."
                  if top3 < 35 else "Protect the top categories' stock and build campaigns for the next 5 categories."}


def retention_insight(k):
    if not k["customers"]: return EMPTY
    extra = k["customers"] * 0.01; value = extra * k["aov"]
    return {"what": f"Only {k['repeat_rate']:.1f}% of customers ({k['repeat_customers']:,} of {k['customers']:,}) bought again; "
                    f"{k['seg_one']/k['customers']*100:.0f}% bought once.",
            "so_what": f"Raising the repeat rate by 1 point would add about {extra:,.0f} orders (roughly {brl(value)} at the current "
                       f"AOV of R$ {k['aov']:,.2f}). The data covers about 2 years, so true retention may be understated.",
            "do": "Send a follow-up offer within 30 days of delivery, starting with the first-purchase categories that retain best."}


def delivery_insight(k, by_state):
    if not k["delivered"]: return EMPTY
    worst = by_state[by_state["orders"] >= 30].head(3) if not by_state.empty else by_state
    w = ", ".join(f"{s} ({r.late_pct:.0f}%)" for s, r in worst.iterrows()) or "n/a"
    return {"what": f"{k['on_time_pct']:.1f}% of {k['delivered']:,} deliveries arrive on time (average {k['avg_delivery_days']:.1f} days); "
                    f"the worst states are {w} late.",
            "so_what": f"Late orders are {k['late_pct']:.1f}% of volume but concentrated in a few regions.",
            "do": "Renegotiate carrier SLAs or lengthen promised dates in the worst states."}


def satisfaction_insight(k, orders):
    if not (_n(k["review_on_time"]) and _n(k["review_late"])): return EMPTY
    gap = k["review_on_time"] - k["review_late"]; share = M.low_review_share_from_late(orders)
    return {"what": f"Late orders score {gap:.1f} points lower ({k['review_late']:.2f} vs {k['review_on_time']:.2f}). "
                    f"They are {k['late_pct']:.1f}% of deliveries but {share:.0f}% of 1-2 star reviews.",
            "so_what": "Delivery delays are strongly linked to unhappy customers; this is an association in observational "
                       "data, not proven causation (late orders may also differ in product or seller).",
            "do": "Proactively message customers whose order will miss its date and offer a small goodwill voucher."}


def opportunity_sizing(items, orders, k):
    """Revenue exposed to late delivery and the upside of +1pt repeat rate."""
    late_ids = orders.loc[orders["is_late"], "order_id"]
    late_rev = items.loc[items["order_id"].isin(late_ids), "price"].sum()
    gap = (k["review_on_time"] - k["review_late"]) if _n(k["review_on_time"]) and _n(k["review_late"]) else np.nan
    return {"late_revenue": late_rev, "late_share_rev": late_rev / k["revenue"] * 100 if k["revenue"] else np.nan,
            "repeat_orders": k["customers"] * 0.01, "repeat_value": k["customers"] * 0.01 * k["aov"] if k["aov"] == k["aov"] else np.nan,
            "review_uplift": (k["late_pct"] / 100 * gap) if _n(gap) else np.nan}


def top_problems(k, ms, cat, by_state, by_seller, opp, n=5):
    """Ranked list of dicts {severity, kind, title, evidence, action}."""
    P = []
    def add(sev, kind, title, ev, act, impact=0.0): P.append(dict(severity=sev, kind=kind, title=title, evidence=ev, action=act, impact=impact))
    if _n(k["late_pct"]):
        sev = "High" if k["late_pct"] >= 10 else "Medium" if k["late_pct"] >= 5 else "Low"
        add(sev, "Problem", "Late deliveries", f"{k['late_pct']:.1f}% of orders late; {brl(opp['late_revenue'])} of revenue ({opp['late_share_rev']:.1f}%) sits on late orders.",
            "Audit slowest carriers and routes; set realistic delivery promises.", opp["late_revenue"])
    if _n(k["review_on_time"]) and _n(k["review_late"]):
        gap = k["review_on_time"] - k["review_late"]
        add("High" if gap >= 1 else "Medium" if gap >= .5 else "Low", "Problem", "Delivery delays hurt satisfaction",
            f"Late orders average {k['review_late']:.2f} stars vs {k['review_on_time']:.2f} on time (association, not proof).",
            "Trigger a service-recovery message for orders at risk of lateness.", gap * 1e5)
    if _n(k["repeat_rate"]):
        add("High" if k["repeat_rate"] < 5 else "Medium" if k["repeat_rate"] < 10 else "Low", "Opportunity", "Customers rarely return",
            f"Repeat rate {k['repeat_rate']:.1f}%; +1 pt is worth about {brl(opp['repeat_value'])}.",
            "Launch post-purchase email/voucher flows.", opp["repeat_value"])
    if not cat.empty:
        t3 = cat["share"].head(3).sum()
        add("High" if t3 >= 40 else "Medium" if t3 >= 30 else "Low", "Problem", "Revenue concentrated in few categories",
            f"Top 3 categories = {t3:.0f}% of revenue ({', '.join(cat.index[:3])}).", "Diversify; invest in the next tier of categories.", t3 * 1e4)
    if len(ms) >= 6:
        a, b = ms["revenue"].tail(3).mean(), ms["revenue"].iloc[-6:-3].mean()
        ch = (a / b - 1) * 100 if b else np.nan
        if _n(ch): add("High" if ch < -5 else "Medium" if ch < 2 else "Low", "Problem" if ch < 2 else "Opportunity", "Growth has stalled" if ch < 2 else "Growth continues",
                       f"Last 3 months average {brl(a)}/month, {ch:+.1f}% vs the 3 months before.", "Revisit acquisition channels and seasonal campaigns.", abs(a - b) * 3)
    ws = by_state[by_state["orders"] >= 30] if not by_state.empty else by_state
    if not ws.empty:
        r = ws.iloc[0]
        add("High" if r.late_pct >= 15 else "Medium" if r.late_pct >= 10 else "Low", "Problem", f"Delivery problem region: {ws.index[0]}",
            f"{r.late_pct:.0f}% late across {int(r.orders):,} orders (avg {r.avg_days:.1f} days).", "Work with regional carriers or add a closer fulfilment point.", r.late_pct * r.orders)
    if not by_seller.empty:
        r = by_seller.iloc[0]
        add("High" if r.late_pct >= 25 else "Medium" if r.late_pct >= 15 else "Low", "Problem", "Worst seller on delivery",
            f"Seller {str(by_seller.index[0])[:8]}... is {r.late_pct:.0f}% late over {int(r.orders):,} orders.", "Put the seller on a performance plan.", r.late_pct * r.orders)
    prem = cat[cat["orders"] >= 100]
    if not prem.empty and k["aov"] == k["aov"]:
        r = prem.sort_values("aov", ascending=False).iloc[0]
        add("Medium" if r.aov > 3 * k["aov"] else "Low", "Opportunity", f"Premium basket: {prem['aov'].idxmax()}",
            f"AOV R$ {r.aov:,.0f} vs R$ {k['aov']:,.0f} overall on {int(r.orders):,} orders.", "Test targeted promotion of high-ticket categories.", r.revenue)
    P.sort(key=lambda p: (SEV_RANK[p["severity"]], -p["impact"]))
    return P[:n]
