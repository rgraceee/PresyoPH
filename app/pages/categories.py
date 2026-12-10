"""Screen 3: Household Necessities.

All charts, tables, lists, and captions are built from rows stored in the
database through backend/data.py. No generated, interpolated, or resampled values.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.ui import queries, shell, tokens
from app.ui.charts import LAYOUT
from app.ui.components import md, section_card, esc, period_dropdown, PERIODS, PERIOD_LABELS, PERIOD_DTICK
from app.ui.layout import month_label, month_options
from app.ui.interpret import (
    category_comparison_caption,
    fastest_rising_caption,
)
from backend import data

BAR_COLORS = ["#1B5E4B", "#E9AA2B", "#EE7B30", "#D94B3D", "#6FA06B", "#8FA06B"]


def category_trend_figure(series, average, name, period):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=series["date"], y=series["value"], mode="lines+markers", name=name, fill="tozeroy",
                             line=dict(color=tokens.INDICATOR_COLORS["cpi"], width=3), fillcolor="rgba(27,94,75,0.07)",
                             hovertemplate="%{y:.1f}<extra>" + name + "</extra>"))
    fig.add_trace(go.Scatter(x=average["date"], y=average["value"], mode="lines", name="All categories average",
                             line=dict(color="#9CA3AF", width=2, dash="dash"), hovertemplate="%{y:.1f}<extra>All items</extra>"))
    low = min(series["value"].min(), average["value"].min())
    fig.update_layout(**LAYOUT, height=380, yaxis=dict(title="Price index (2018 = 100)", range=[low * 0.92, series["value"].max() * 1.06],
                                                     gridcolor="#e8e8de"))
    fig.update_xaxes(tickformat="%b %Y", dtick=PERIOD_DTICK[period], showgrid=False)
    return fig


def comparison_bars(ranking, selected_label):
    values = ranking["value"]
    scale = values.max()
    rows = []
    for i, r in ranking.reset_index(drop=True).iterrows():
        color = BAR_COLORS[min(i, len(BAR_COLORS) - 1)]
        bold = "font-weight:800" if r["label"] == selected_label else ""
        rows.append(f'<tr><td style="font-size:11.5px;width:42%;{bold}">{shell.esc(r["label"])}</td>'
                    f'<td><div class="pp-bar"><i style="width:{r["value"] / scale * 100:.1f}%;background:{color}"></i></div></td>'
                    f'<td class="num" style="font-weight:700;width:48px">{r["value"]:.1f}</td></tr>')
    st.markdown(f'<div class="pp-tbl-wrap"><table class="pp-tbl">{"".join(rows)}</table></div>', unsafe_allow_html=True)


def _fastest_rising_rows(changes, max_rows=8):
    """Build ranked rows: rank badge, category name, percent change right-aligned."""
    rows = []
    for _, r in changes.head(max_rows).iterrows():
        change = r["change_pct"]
        tone = "up" if change >= 0 else "down"
        arrow = "▲" if change >= 0 else "▼"
        rows.append({
            "rank": int(r["rank"]),
            "name": shell.esc(r["label"]),
            "change": f"{arrow} {abs(change):.1f}%",
            "tone": tone,
        })
    return rows


def render():
    shell.page_header("Household Necessities Category Analysis",
                      "Compare price movements across the essential categories that shape Filipino household expenses.",
                      "")

    categories = data.list_categories()
    labels = list(categories["label"])
    items = categories.set_index("label")["item"]
    if st.session_state.get("cat_select") not in labels:
        st.session_state["cat_select"] = labels[0]

    latest_month = month_options("cpi")[-1]

    # ── Filters: dropdowns, toggle and current index on one row ──
    with section_card("Filters", "Pick a necessity category and time period.", icon="trend"):
        c1, c2, c3, c4 = st.columns([1.5, 1.1, 1.1, 1.3], vertical_alignment="bottom")
        with c1:
            label = c1.selectbox("Necessity Category", labels, key="cat_select")
        with c2:
            period = period_dropdown("cat_period", default="6M", label_visibility="visible")
        with c3:
            show_all = c3.toggle("Show all 13 categories", key="cat_all",
                                 help="PSA publishes thirteen commodity groups.")

        if PERIODS[period] is None:
            start = data.get_date_range("cpi")[0]
        else:
            start = latest_month - pd.DateOffset(months=PERIODS[period] - 1)
        series = data.get_series("cpi", start, latest_month, item=items[label])
        average = data.get_series("cpi", start, latest_month)
        if not series.empty:
            change = (series["value"].iloc[-1] / series["value"].iloc[0] - 1) * 100
        else:
            change = 0
        with c4:
            shell.filter_stat("Current Category Index", f"{series['value'].iloc[-1]:.1f}" if not series.empty else "n/a",
                              f"{'▲' if change >= 0 else '▼'} {abs(change):.1f}% vs. start of period",
                              tone="dn" if change > 0 else "up")

    # ── Category Price Trend ──
    with section_card("Category Price Trend", f"Price index movement for {label.lower()} — {PERIOD_LABELS[period]}", right=PERIOD_LABELS[period], icon="trend"):
        if series.empty:
            st.info(f"No data available for {label} during {PERIOD_LABELS[period]}.")
            md(f'<div class="pp-interp"><b>What this shows:</b> '
               f'No data available for {label} during {PERIOD_LABELS[period]}.</div>')
        else:
            st.plotly_chart(category_trend_figure(series, average, label, period), config={"displayModeBar": False})
            first_val = float(series["value"].iloc[0])
            last_val = float(series["value"].iloc[-1])
            period_word = PERIOD_LABELS[period]
            change = last_val - first_val
            direction = "rose" if change > 0 else "fell" if change < 0 else "was flat"
            vs_avg = "above" if last_val > float(average["value"].iloc[-1]) else "below" if last_val < float(average["value"].iloc[-1]) else "at"
            caption = (f"{label} {direction} from {first_val:.1f} in {series['date'].iloc[0]:%b %Y} "
                       f"to {last_val:.1f} in {series['date'].iloc[-1]:%b %Y} ({change:+.1f} index points) over "
                       f"{period_word}. It ended {vs_avg} the all-items average.")
            md(f'<div class="pp-interp"><b>What this shows:</b> {caption}</div>')

    # ── Category Comparison + Fastest-Rising (side by side, equal height) ──
    ranking = data.get_category_comparison("cpi")
    if not show_all:
        top = ranking.head(6)
        ranking_view = top if label in set(top["label"]) else ranking[ranking["label"].isin(set(top["label"]) | {label})]
    else:
        ranking_view = ranking

    compare, rank = st.columns(2)
    with compare:
        with section_card("Category Comparison", f"Current index, {month_label(ranking.attrs['date'])}", right="Price index", icon="chart"):
            if ranking_view.empty:
                st.info("No category comparison data available.")
                md('<div class="pp-interp"><b>What this shows:</b> '
                   'No category comparison data available.</div>')
            else:
                comparison_bars(ranking_view, label)
                caption = category_comparison_caption(ranking_view, month_label(ranking.attrs['date']), data.NATIONAL)
                md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')
    with rank:
        changes = queries.get_category_changes(max(1, len(series) - 1)) if not series.empty else queries.get_category_changes(1)
        with section_card("Fastest-Rising Categories", "Ranked by change in the selected period", right="Change", icon="chart"):
            if changes.empty:
                st.info("No category change data available.")
                md('<div class="pp-interp"><b>What this shows:</b> '
                   'No category change data available.</div>')
            else:
                rows = _fastest_rising_rows(changes if show_all else changes.head(6), max_rows=8)
                items_html = ""
                for row in rows:
                    items_html += (
                        f'<div class="pp-rank-row">'
                        f'<div class="pp-rank-badge">{row["rank"]}</div>'
                        f'<div class="pp-rank-name">{row["name"]}</div>'
                        f'<span class="pp-rank-change {row["tone"]}">{row["change"]}</span>'
                        f'</div>'
                    )
                md(f'<div class="pp-rank-list">{items_html}</div>')
                caption = fastest_rising_caption(changes if show_all else changes.head(6), PERIOD_LABELS[period], data.NATIONAL)
                md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')

    st.caption("Categories are PSA's 13 commodity groups. Item-level prices are not part of the datasets used by PresyoPH.")


render()