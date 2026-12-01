"""Screen 2: Cost-of-Living Trends."""

import plotly.graph_objects as go
import streamlit as st

from app import theme
from app.ui import shell, tokens
from app.ui.components import ICONS, themed_figure, section_card, stat_card, md
from app.ui.layout import area_label, area_options, month_label, month_options
from backend import data


def dual_axis_figure(cpi, inflation, height=620):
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
    fig.update_xaxes(showgrid=False)
    return fig


def render():
    shell.page_header("Cost-of-Living Trend Analysis",
                      "Track historical price movements and inflation patterns across the Philippines.",
                      "")

    months = month_options("cpi")
    with section_card("Analysis Filters", "Refine the trend data shown below.", icon="trend"):
        c1, c2, c3 = st.columns([1.6, 1.1, 1.1], vertical_alignment="center")
        area = c1.selectbox("Region", area_options(), format_func=area_label, key="trend_area")
        start = c2.selectbox("Start Date", months, index=0, format_func=month_label, key="trend_start")
        end_months = [m for m in months if m >= start]
        end = c3.selectbox("End Date", end_months, index=len(end_months) - 1, format_func=month_label, key="trend_end")

    cpi = data.get_series("cpi", start, end, area)
    inflation = data.get_series("inflation", start, end, area)

    main, side = st.columns([2.6, 1])
    with main:
        with section_card("CPI and Inflation Trend",
                          "Consumer Price Index with the monthly inflation rate comparison",
                          right=f"{month_label(start)} to {month_label(end)}", icon="chart"):
            st.plotly_chart(dual_axis_figure(cpi, inflation), config={"displayModeBar": False})
            md('<div class="pp-chart-note">Inflation available from January 2019. Published PSA data; none projected '
               '(see Forecasting).</div>')
    with side:
        with section_card("Period Summary", area_label(area), icon="chart"):
            stats = data.get_period_stats("cpi", start, end, area)
            stat_card("Highest", f"{stats['highest']['value']:.1f}", month_label(stats["highest"]["date"]), "▲", "green")
            stat_card("Lowest", f"{stats['lowest']['value']:.1f}", month_label(stats["lowest"]["date"]), "▼", "red")
            stat_card("Average", f"{stats['average']:.1f}", f"{stats['months']} months", "÷", "amber")

        with section_card("Trend Insight", None, icon="bulb"):
            md(f'<div class="pp-insight-headline">CPI changed by {stats["percent_change"]:+.1f}% from '
               f'{month_label(stats["start"])} to {month_label(stats["end"])}.</div>')
            if not inflation.empty:
                istats = data.get_period_stats("inflation", start, end, area)
                md(f'<div class="pp-insight-sub">Inflation: highest {istats["highest"]["value"]:.1f}% '
                   f'({month_label(istats["highest"]["date"])}), lowest {istats["lowest"]["value"]:.1f}% '
                   f'({month_label(istats["lowest"]["date"])}), average {istats["average"]:.1f}%.</div>')


render()
