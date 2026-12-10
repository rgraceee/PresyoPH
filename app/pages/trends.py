"""Screen 2: Cost-of-Living Trends.

All charts and captions are built from rows stored in the database
through backend/data.py. No generated, interpolated, or resampled values.
"""

import plotly.graph_objects as go
import pandas as pd
import streamlit as st

from app import theme
from app.ui import shell, tokens
from app.ui.components import ICONS, themed_figure, section_card, stat_card, md, esc, period_dropdown, PERIODS, PERIOD_LABELS, PERIOD_DTICK
from app.ui.layout import area_label, area_options, month_label, month_options
from app.ui.interpret import cpi_inflation_caption
from backend import data


def dual_axis_figure(cpi, inflation, period, height=620):
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=cpi["date"], y=cpi["value"], name="Consumer Price Index", mode="lines",
        line=dict(color=tokens.INDICATOR_COLORS["cpi"], width=3),
        hovertemplate="%{x|%b %Y}<br>CPI: %{y:.1f}<extra></extra>",
    ))
    if not inflation.empty:
        fig.add_trace(go.Scatter(
            x=inflation["date"], y=inflation["value"], name="Inflation rate", mode="lines", yaxis="y2",
            line=dict(color=tokens.INDICATOR_COLORS["inflation"], width=3),
            hovertemplate="%{x|%b %Y}<br>Inflation: %{y:.1f}%<extra></extra>",
        ))
    low = cpi["value"].min()
    themed_figure(fig, height=height)
    fig.update_layout(
        yaxis=dict(title="", range=[max(0, low * 0.9), cpi["value"].max() * 1.05],
                   showgrid=True, gridcolor="#e8e8de"),
        yaxis2=dict(title="", overlaying="y", side="right", ticksuffix="%",
                    showgrid=False, rangemode="tozero"),
    )
    fig.update_xaxes(tickformat="%b %Y", dtick=PERIOD_DTICK[period], showgrid=False)
    return fig


def render():
    shell.page_header("Cost-of-Living Trend Analysis",
                      "Track historical price movements and inflation patterns across the Philippines.",
                      "")

    latest_month = month_options("cpi")[-1]
    with section_card("Analysis Filters", "Refine the trend data shown below.", icon="trend"):
        c1, c2 = st.columns([2.0, 1.4], vertical_alignment="top")
        area = c1.selectbox("Region", area_options(), format_func=area_label, key="trend_area")
        with c2:
            period = period_dropdown("trend_period", default="12M", label_visibility="visible")

    if PERIODS[period] is None:
        start = month_options("cpi")[0]
    else:
        start = latest_month - pd.DateOffset(months=PERIODS[period] - 1)
    end = latest_month

    cpi = data.get_series("cpi", start, end, area)
    inflation = data.get_series("inflation", start, end, area)

    main, side = st.columns([2.6, 1])
    with main:
        with section_card("CPI and Inflation Trend",
                          f"Consumer Price Index with the monthly inflation rate comparison — {PERIOD_LABELS[period]}",
                          right=f"{month_label(start)} to {month_label(end)}", icon="chart"):
            if cpi.empty:
                st.info(f"No CPI data available for {area_label(area)} during {PERIOD_LABELS[period]}.")
                md('<div class="pp-interp"><b>What this shows:</b> '
                   f'No CPI data available for {area_label(area)} during {PERIOD_LABELS[period]}.</div>')
            else:
                st.plotly_chart(dual_axis_figure(cpi, inflation, period), config={"displayModeBar": False})
                caption = cpi_inflation_caption(cpi, inflation, month_label(start), month_label(end), area, PERIOD_LABELS[period])
                md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')
    with side:
        with section_card("Period Summary", area_label(area), icon="chart"):
            if cpi.empty:
                st.info("No data available for the selected period.")
            else:
                stats = data.get_period_stats("cpi", start, end, area)
                stat_card("Highest", f"{stats['highest']['value']:.1f}", month_label(stats["highest"]["date"]), "▲", "green")
                stat_card("Lowest", f"{stats['lowest']['value']:.1f}", month_label(stats["lowest"]["date"]), "▼", "red")
                stat_card("Average", f"{stats['average']:.1f}", f"{stats['months']} months", "÷", "amber")

        with section_card("Trend Insight", None, icon="bulb"):
            if cpi.empty:
                st.info("No data available for the selected period.")
            else:
                md(f'<div class="pp-insight-headline">CPI changed by {stats["percent_change"]:+.1f}% from '
                   f'{month_label(stats["start"])} to {month_label(stats["end"])}.</div>')
                if not inflation.empty:
                    istats = data.get_period_stats("inflation", start, end, area)
                    md(f'<div class="pp-insight-sub">Inflation: highest {istats["highest"]["value"]:.1f}% '
                       f'({month_label(istats["highest"]["date"])}), lowest {istats["lowest"]["value"]:.1f}% '
                       f'({month_label(istats["lowest"]["date"])}), average {istats["average"]:.1f}%.</div>')


def _empty_state():
    md('<div class="pp-empty"><b>No data available</b> for the selected filters. '
       'Try adjusting the region or period.</div>')


render()
