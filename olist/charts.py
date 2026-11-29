"""Layer 3 - Plotly figure builders. Each returns a go.Figure (or None when there is no data).
Titles state the takeaway; axes carry units; palette: teal = good, red-orange = bad."""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from .config import GOOD, BAD, NEUTRAL, DARK, LIGHT, SEQ_SCALE, DELAY_BUCKETS

FONT = dict(family="Inter, Segoe UI, Arial", size=12, color=DARK)


def brl(x, d=2):
    """R$ 1.26M / R$ 845K / R$ 137.75 style abbreviations."""
    if x is None or pd.isna(x): return "n/a"
    a = abs(x)
    if a >= 1e6: return f"R$ {x/1e6:,.{d}f}M"
    if a >= 1e4: return f"R$ {x/1e3:,.0f}K"
    return f"R$ {x:,.2f}"


def _base(fig, title, h=360, xt=None, yt=None, legend=False):
    fig.update_layout(title=dict(text=title, x=0, font=dict(size=14)), height=h, font=FONT,
                      margin=dict(l=10, r=10, t=55, b=10), plot_bgcolor="white", paper_bgcolor="white",
                      showlegend=legend, legend=dict(orientation="h", y=-0.2),
                      hoverlabel=dict(bgcolor="white", font_size=12))
    fig.update_xaxes(title=xt, showgrid=False, linecolor=LIGHT)
    fig.update_yaxes(title=yt, gridcolor=LIGHT, zeroline=False)
    return fig


def sparkline(values, color=GOOD):
    fig = go.Figure(go.Scatter(y=list(values), mode="lines", line=dict(color=color, width=2),
                               fill="tozeroy", fillcolor="rgba(15,139,141,0.10)", hoverinfo="skip"))
    fig.update_layout(height=42, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                      xaxis=dict(visible=False), yaxis=dict(visible=False),
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
    return fig

# ----------------------------------------------------------------------------- page 1
METRIC_META = {"revenue": ("Revenue", "R$", brl), "orders": ("Orders", "orders", lambda v: f"{v:,.0f}"),
               "aov": ("Average order value", "R$", lambda v: f"R$ {v:,.2f}")}


def monthly_trend(ms, metric, selected_month=None):
    if ms.empty: return None
    name, unit, fmt = METRIC_META[metric]
    total = ms[metric].sum() if metric != "aov" else np.nan
    cd = np.column_stack([[fmt(v) for v in ms[metric]],
                          ms[metric].pct_change().mul(100).replace([np.inf, -np.inf], np.nan).fillna(np.nan),
                          (ms[metric] / total * 100) if metric != "aov" else np.full(len(ms), np.nan)])
    ht = ("<b>%{x|%b %Y}</b><br>" + name + ": %{customdata[0]}<br>MoM: %{customdata[1]:+.1f}%"
          + ("" if metric == "aov" else "<br>Share of period: %{customdata[2]:.1f}%") + "<extra></extra>")
    fig = go.Figure(go.Scatter(x=ms.index, y=ms[metric], mode="lines+markers", name=name,
                               line=dict(color=GOOD, width=3), marker=dict(size=7, color=GOOD),
                               customdata=cd, hovertemplate=ht))
    if metric != "orders":   # secondary axis: orders (clearly labelled)
        fig.add_trace(go.Scatter(x=ms.index, y=ms["orders"], name="Orders (right axis)", yaxis="y2",
                                 line=dict(color=NEUTRAL, width=2, dash="dot"),
                                 hovertemplate="%{x|%b %Y}<br>Orders: %{y:,.0f}<extra></extra>"))
        fig.update_layout(yaxis2=dict(title="Orders (right axis)", overlaying="y", side="right",
                                      showgrid=False, rangemode="tozero"))
    pk = ms[metric].idxmax()
    fig.add_annotation(x=pk, y=ms.loc[pk, metric], text=f"Peak {pk:%b %Y}: {fmt(ms.loc[pk, metric])}",
                       showarrow=True, arrowhead=2, ax=-70, ay=-35, font=dict(color=DARK, size=11))
    p18 = ms[(ms.index >= "2018-01-01") & (ms.index <= "2018-08-01")]
    if len(p18) >= 4:
        fig.add_vrect(x0=p18.index.min(), x1=p18.index.max(), fillcolor=NEUTRAL, opacity=0.12, line_width=0)
        fig.add_annotation(x=p18.index[len(p18)//2], y=p18[metric].max(), yshift=28,
                           text=f"2018 plateau: avg {fmt(p18[metric].mean())}/month", showarrow=False,
                           font=dict(size=11, color=DARK))
    if selected_month is not None and selected_month in ms.index:
        fig.add_vline(x=selected_month, line_color=DARK, line_dash="dash")
    title = f"{name} peaked in {pk:%b %Y}" + (" and has since levelled off" if len(p18) >= 4 else "")
    _base(fig, title, 380, None, f"{name} ({unit})", True)
    fig.update_yaxes(rangemode="tozero")
    if metric != "orders":
        fig.update_layout(yaxis2=dict(title="Orders (right axis)", showgrid=False, rangemode="tozero"))
    return fig


def growth_bars(ms):
    g = ms["mom_growth"].dropna()
    if g.empty: return None
    fig = go.Figure(go.Bar(x=g.index, y=g, marker_color=[GOOD if v >= 0 else BAD for v in g],
                           hovertemplate="%{x|%b %Y}<br>MoM growth: %{y:+.1f}%<extra></extra>"))
    up = int((g >= 0).sum())
    _base(fig, f"Revenue grew in {up} of {len(g)} months; growth has stalled recently", 300, None,
          "Revenue growth vs prior month (%)")
    fig.add_hline(y=0, line_color=DARK, line_width=1)
    return fig


def top_categories(cat, n, pct_view, selected=None):
    t = cat.head(n).iloc[::-1]
    if t.empty: return None
    x = t["share"] if pct_view else t["revenue"]
    colors = [DARK if (selected and c == selected) else GOOD for c in t.index]
    fig = go.Figure(go.Bar(
        x=x, y=t.index, orientation="h", marker_color=colors,
        customdata=np.column_stack([[brl(v) for v in t["revenue"]], t["share"], t["orders"]]),
        hovertemplate="<b>%{y}</b><br>Revenue: %{customdata[0]}<br>Share of total: %{customdata[1]:.1f}%"
                      "<br>Orders: %{customdata[2]:,.0f}<extra></extra>"))
    top3 = cat["share"].head(3).sum()
    _base(fig, f"Top 3 categories bring {top3:.0f}% of revenue", max(320, 26 * n + 90),
          "Share of revenue (%)" if pct_view else "Revenue (R$)", None)
    fig.update_layout(clickmode="event+select"); fig.update_traces(selected_marker_color=DARK)
    return fig


def category_scatter(cat, min_orders):
    t = cat[cat["orders"] >= min_orders].reset_index()
    if t.empty: return None
    fig = px.scatter(t, x="orders", y="aov", size="revenue", hover_name="category", size_max=48,
                     color_discrete_sequence=[GOOD], custom_data=["revenue", "share"])
    fig.update_traces(hovertemplate="<b>%{hovertext}</b><br>Orders: %{x:,.0f}<br>AOV: R$ %{y:,.2f}"
                      "<br>Revenue: R$ %{customdata[0]:,.0f} (%{customdata[1]:.1f}%)<extra></extra>",
                      marker=dict(opacity=0.65, line=dict(width=0)))
    for _, r in t.nlargest(4, "revenue").iterrows():
        fig.add_annotation(x=r["orders"], y=r["aov"], text=r["category"], showarrow=False, yshift=18,
                           font=dict(size=10))
    top = t.nlargest(1, "aov").iloc[0]
    _base(fig, f"Volume vs premium: {top['category']} sells fewer orders at the highest basket "
               f"(R$ {top['aov']:,.0f})", 380, "Orders (count)", "Average order value (R$)")
    return fig


def state_bar(st_tbl, n, selected=None, pct_view=False):
    t = st_tbl.head(n).iloc[::-1]
    if t.empty: return None
    fig = go.Figure(go.Bar(
        x=t["share"] if pct_view else t["revenue"], y=t.index, orientation="h",
        marker_color=[DARK if s == selected else GOOD for s in t.index],
        customdata=np.column_stack([[brl(v) for v in t["revenue"]], t["share"], t["orders"]]),
        hovertemplate="<b>%{y}</b><br>Revenue: %{customdata[0]}<br>Share: %{customdata[1]:.1f}%"
                      "<br>Orders: %{customdata[2]:,.0f}<extra></extra>"))
    lead = st_tbl["share"].iloc[0]
    _base(fig, f"{st_tbl.index[0]} alone brings {lead:.0f}% of revenue", 380,
          "Share of revenue (%)" if pct_view else "Revenue (R$)", "Customer state")
    fig.update_layout(clickmode="event+select"); fig.update_traces(selected_marker_color=DARK)
    return fig

# ----------------------------------------------------------------------------- page 2
def segment_donut(seg):
    if seg.sum() == 0: return None
    fig = go.Figure(go.Pie(labels=seg.index, values=seg.values, hole=0.62, sort=False,
                           marker_colors=[NEUTRAL, GOOD, DARK], textinfo="percent",
                           hovertemplate="%{label}: %{value:,.0f} customers (%{percent})<extra></extra>"))
    _base(fig, f"{seg['One-time']/seg.sum()*100:.0f}% of customers bought only once", 340, legend=True)
    return fig


def repeat_bars(rb, title, label, top=True, n=12):
    if rb.empty: return None
    t = (rb.head(n) if top else rb.tail(n)).iloc[::-1]
    avg = rb["repeat"].sum() / rb["customers"].sum() * 100
    fig = go.Figure(go.Bar(x=t["repeat_rate"], y=t.index, orientation="h",
                           marker_color=[GOOD if v >= avg else BAD for v in t["repeat_rate"]],
                           customdata=np.column_stack([t["customers"], t["repeat"]]),
                           hovertemplate="<b>%{y}</b><br>Repeat rate: %{x:.2f}%<br>Customers: "
                                         "%{customdata[0]:,.0f}<br>Repeat customers: %{customdata[1]:,.0f}<extra></extra>"))
    fig.add_vline(x=avg, line_dash="dash", line_color=DARK, annotation_text=f"Avg {avg:.1f}%")
    _base(fig, title, max(320, 24 * len(t) + 100), "Repeat purchase rate (%)", label)
    return fig


def cohort_heatmap(co):
    if co.empty: return None
    fig = go.Figure(go.Heatmap(
        z=co.values, x=[f"+{k}" for k in co.columns], y=[f"{m:%b %Y}" for m in co.index],
        colorscale=SEQ_SCALE, colorbar=dict(title="% back"), hoverongaps=False,
        hovertemplate="Cohort %{y}<br>%{x} months later: %{z:.2f}% ordered again<extra></extra>"))
    _base(fig, "Few customers return, even a year after their first order", 420,
          "Months since first purchase", "First-purchase month")
    fig.update_yaxes(autorange="reversed")
    return fig

# ----------------------------------------------------------------------------- page 3
def ontime_donut(k):
    fig = go.Figure(go.Pie(labels=["On-time", "Late"], values=[k["on_time_n"], k["late_n"]], hole=0.65,
                           sort=False, marker_colors=[GOOD, BAD], textinfo="percent",
                           hovertemplate="%{label}: %{value:,.0f} orders (%{percent})<extra></extra>"))
    fig.add_annotation(text=f"<b>{k['on_time_pct']:.1f}%</b><br>on time", showarrow=False, font=dict(size=18))
    _base(fig, f"{k['late_pct']:.1f}% of deliveries arrive after the promised date", 340, legend=True)
    return fig


def delivery_hist(d):
    if d.empty: return None
    d = d.assign(estimated_days=(d["delivery_days"] - d["delay_days"]))
    fig = px.histogram(d, x="delivery_days", color="delivery_status", nbins=60, barmode="stack",
                       color_discrete_map={"On-time": GOOD, "Late": BAD}, range_x=[0, 60])
    promised = d["estimated_days"].mean()
    fig.add_vline(x=promised, line_dash="dash", line_color=DARK,
                  annotation_text=f"Avg promised: {promised:.0f} days")
    _base(fig, f"Typical delivery takes {d['delivery_days'].median():.0f} days; the long tail is where late orders sit",
          340, "Days from purchase to delivery", "Orders (count)", True)
    return fig


def late_by_state(ds):
    if ds.empty: return None
    t = ds.sort_values("late_pct", ascending=False).head(15).iloc[::-1]
    avg = (ds["late_pct"] * ds["orders"]).sum() / ds["orders"].sum()
    fig = go.Figure(go.Bar(x=t["late_pct"], y=t.index, orientation="h",
                           marker_color=[BAD if v > avg else NEUTRAL for v in t["late_pct"]],
                           customdata=np.column_stack([t["avg_days"], t["orders"]]),
                           hovertemplate="<b>%{y}</b><br>Late: %{x:.1f}%<br>Avg delivery: %{customdata[0]:.1f} days"
                                         "<br>Orders: %{customdata[1]:,.0f}<extra></extra>"))
    fig.add_vline(x=avg, line_dash="dash", line_color=DARK, annotation_text=f"Avg {avg:.1f}%")
    _base(fig, f"Worst region: {ds['late_pct'].idxmax()} has {ds['late_pct'].max():.0f}% late deliveries",
          420, "Late deliveries (% of orders)", "Customer state")
    return fig


def late_trend(ms):
    t = ms.dropna(subset=["late_pct"])
    if t.empty: return None
    thr = t["late_pct"].mean() + t["late_pct"].std(ddof=0)
    spikes = t[t["late_pct"] > thr]
    fig = go.Figure(go.Scatter(x=t.index, y=t["late_pct"], mode="lines+markers", line=dict(color=NEUTRAL, width=2),
                               marker=dict(size=7, color=[BAD if m in spikes.index else NEUTRAL for m in t.index]),
                               hovertemplate="%{x|%b %Y}<br>Late: %{y:.1f}%<extra></extra>"))
    for m, r in spikes.iterrows():
        fig.add_annotation(x=m, y=r["late_pct"], text=f"{m:%b %y}", showarrow=False, yshift=14,
                           font=dict(color=BAD, size=10))
    _base(fig, "Late deliveries spike around peak-demand months" if len(spikes) else "Late deliveries by month",
          340, None, "Late deliveries (% of orders)")
    fig.update_yaxes(rangemode="tozero")
    return fig


def late_ranked(t, title, label, n=10):
    if t.empty: return None
    t = t.head(n).iloc[::-1]
    fig = go.Figure(go.Bar(x=t["late_pct"], y=[str(i)[:14] for i in t.index], orientation="h", marker_color=BAD,
                           customdata=np.column_stack([t["orders"], t["avg_review"]]),
                           hovertemplate="<b>%{y}</b><br>Late: %{x:.1f}%<br>Orders: %{customdata[0]:,.0f}"
                                         "<br>Avg review: %{customdata[1]:.2f}<extra></extra>"))
    _base(fig, title, 340, "Late deliveries (% of orders)", label)
    return fig

# ----------------------------------------------------------------------------- page 4
def hero_review(k):
    if pd.isna(k["review_on_time"]) or pd.isna(k["review_late"]): return None
    gap = k["review_on_time"] - k["review_late"]
    fig = go.Figure(go.Bar(x=["On-time", "Late"], y=[k["review_on_time"], k["review_late"]],
                           marker_color=[GOOD, BAD], text=[f"{k['review_on_time']:.2f}", f"{k['review_late']:.2f}"],
                           textposition="outside", textfont=dict(size=20),
                           hovertemplate="%{x}: %{y:.2f} / 5<extra></extra>"))
    _base(fig, f"Late deliveries cut review scores by {gap:.1f} points", 380, "Delivery status", "Average review score (1-5)")
    fig.update_yaxes(range=[0, 5.4])
    return fig


def review_dist(dist):
    if dist.empty: return None
    cols = {1: "#B23A1C", 2: BAD, 3: "#C9CFD6", 4: "#5DB5B6", 5: GOOD}
    fig = go.Figure()
    for s in [1, 2, 3, 4, 5]:
        fig.add_trace(go.Bar(y=dist.index, x=dist[s], orientation="h", name=f"{s} star", marker_color=cols[s],
                             hovertemplate="%{y}: %{x:.1f}% gave " + f"{s} star<extra></extra>"))
    _base(fig, "Most late orders get 1-2 stars; most on-time orders get 4-5", 300, "Share of reviews (%)", None, True)
    fig.update_layout(barmode="stack"); fig.update_xaxes(range=[0, 100])
    return fig


def review_bucket(rb):
    if rb.empty: return None
    fig = go.Figure(go.Bar(x=rb.index, y=rb["avg"], marker_color=[GOOD] + [BAD] * (len(rb) - 1),
                           customdata=rb["orders"], text=[f"{v:.2f}" for v in rb["avg"]], textposition="outside",
                           hovertemplate="%{x}<br>Avg review: %{y:.2f}<br>Orders: %{customdata:,.0f}<extra></extra>"))
    _base(fig, "The later the order, the lower the score", 340, "Delay vs promised date", "Average review score (1-5)")
    fig.update_yaxes(range=[0, 5.4])
    return fig


def late_vs_review(t, label):
    if len(t) < 3: return None
    fig = px.scatter(t.reset_index(), x="late_pct", y="avg_review", size="orders", hover_name=t.index.name,
                     color_discrete_sequence=[BAD], size_max=34)
    fig.update_traces(hovertemplate="<b>%{hovertext}</b><br>Late: %{x:.1f}%<br>Avg review: %{y:.2f}"
                                    "<br>Orders: %{marker.size:,.0f}<extra></extra>", marker=dict(opacity=0.65))
    if len(t) >= 3:
        m, b = np.polyfit(t["late_pct"], t["avg_review"], 1)
        xs = np.array([t["late_pct"].min(), t["late_pct"].max()])
        fig.add_trace(go.Scatter(x=xs, y=m * xs + b, mode="lines", line=dict(color=DARK, dash="dash"),
                                 hoverinfo="skip", showlegend=False))
    _base(fig, f"{label}s with more late deliveries tend to score lower", 360, "Late deliveries (% of orders)",
          "Average review score (1-5)")
    return fig
