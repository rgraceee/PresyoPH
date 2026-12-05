"""Screen 4: Purchasing Power and Household Finances.

All charts and captions are built from rows stored in the database
through backend/data.py. FIES data is a 2023 snapshot, not affected by filters.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.ui import charts, shell, tokens
from app.ui.charts import LAYOUT
from app.ui.components import section_card, md, esc, period_dropdown, PERIODS, PERIOD_LABELS, PERIOD_DTICK
from app.ui.layout import area_label, area_options, month_label, month_options
from app.ui.interpret import purchasing_power_caption, fies_caption
from backend import data

MEASURES = {"income": "Income", "expenditure": "Spending", "savings": "Savings"}


def trend_figure(series, label, period):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=series["date"], y=series["value"], mode="lines+markers", name=label, fill="tozeroy",
                             line=dict(color=tokens.INDICATOR_COLORS["inflation"], width=3), marker=dict(size=5),
                             fillcolor="rgba(233,170,43,0.10)", hovertemplate="%{y:.2f}<extra>" + label + "</extra>"))
    fig.add_hline(y=1.0, line_dash="dot", line_color="#9CA3AF", annotation_text="2018 purchasing power (₱1.00)",
                  annotation_position="top right")
    fig.update_layout(**LAYOUT, height=355, showlegend=False,
                      yaxis=dict(title="Purchasing power (2018 = ₱1.00)", range=[max(0, series["value"].min() * 0.85), 1.1],
                                 gridcolor="#e8e8de"))
    fig.update_xaxes(tickformat="%b %Y", dtick=PERIOD_DTICK[period], showgrid=False)
    return fig


def group_bars(groups, selected):
    labels = [tokens.DECILE_SHORT[d] for d in groups["decile"]]
    fig = charts.grouped_bar_figure(labels, {MEASURES[m]: groups[m] for m in MEASURES},
                                    {MEASURES[m]: tokens.FIES_COLORS[m] for m in MEASURES}, y_title="Thousand pesos per family",
                                    height=360)
    fig.update_xaxes(title=tokens.INCOME_RANK_AXIS)
    if selected in set(groups["decile"]):
        fig.add_vrect(x0=list(groups["decile"]).index(selected) - 0.5, x1=list(groups["decile"]).index(selected) + 0.5,
                      fillcolor="rgba(27,94,75,0.08)", line_width=0)
    return fig


def render():
    shell.page_header("Purchasing Power and Household Financial Analysis",
                      "Understand how household income, spending, and savings relate to the peso's purchasing power.",
                      shell.pill("Financial data based on the 2023 FIES snapshot", tone="amber"))

    areas = [data.NATIONAL] + data.list_areas("region")
    fies_groups = [d for d in tokens.DECILE_SHORT]
    months = month_options("purchasing_power")
    latest_month = months[-1]

    with section_card("Filters", "Set the income level, area, comparison view, and period below.", icon="trend"):
        c1, c2, c3, c4, c5 = st.columns([1.3, 1.2, 1.1, 1.0, 1.4], vertical_alignment="top")
        group = c1.selectbox("Income Level", fies_groups, format_func=tokens.DECILE_LONG.get, key="pp_group",
                             help="Families are ranked by income and split into ten equal groups. "
                                  "\"10–20%\" is the second-lowest group.")
        area = c2.selectbox("Area", areas, format_func=area_label, key="pp_area_sel")
        view = c3.segmented_control("Comparison View", ["Monthly", "Annual"], default="Monthly",
                                    required=True, key="pp_view")
        period_options = list(PERIODS)
        if view == "Annual":
            period_options = ["3Y", "5Y", "All"]
        with c4:
            md('<div class="pp-filter-label">Period</div>')
            period = period_dropdown("pp_period", options=period_options, default="All")
        with c5:
            shell.filter_stat("Selected household segment", tokens.DECILE_SHORT[group],
                              "FIES 2023 income level", tone="sm")

    if PERIODS[period] is None:
        series = data.get_purchasing_power(area=area)
        shortfall_note = ""
    else:
        start_date = latest_month - pd.DateOffset(months=PERIODS[period] - 1)
        series = data.get_purchasing_power(start=start_date, end=latest_month, area=area)
        if len(series) < PERIODS[period]:
            shortfall_note = f"Only {len(series)} month(s) of data are available; showing all of them."
        else:
            shortfall_note = ""

    if view == "Annual":
        yearly = series.assign(date=series["date"].dt.year).groupby("date", as_index=False)["value"].mean()
        yearly["date"] = yearly["date"].astype(str).add("-01-01").astype("datetime64[ns]")
        series = yearly

    if series.empty:
        with section_card("Purchasing Power Trend",
                          f"Purchasing power of the peso, {area_label(area)} — {PERIOD_LABELS[period]}",
                          right=("Annual average" if view == "Annual" else "Monthly"), icon="trend"):
            st.info(f"No purchasing power data available for {area_label(area)}.")
            md('<div class="pp-interp"><b>What this shows:</b> '
               'No purchasing power data available for the selected area.</div>')
    else:
        if shortfall_note:
            st.info(shortfall_note)

        main, side = st.columns([2.5, 1])
        with main:
            with section_card("Purchasing Power Trend",
                              f"Purchasing power of the peso, {area_label(area)} — {PERIOD_LABELS[period]}",
                              right=("Annual average" if view == "Annual" else "Monthly"), icon="trend"):
                st.plotly_chart(trend_figure(series, "Purchasing power", period), config={"displayModeBar": False})
                caption = purchasing_power_caption(series, area, view, PERIOD_LABELS[period],
                                                   series["date"].iloc[0], series["date"].iloc[-1])
                md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')
        fies = data.get_fies_by_decile(area)
        row = fies[fies["decile"] == group].iloc[0]
        overall = fies[fies["decile"] == "All Income Groups"].iloc[0]
        with side:
            with section_card("Household Snapshot",
                              f"FIES 2023 · {tokens.DECILE_LONG[group]}", icon="house"):
                md('<div class="pp-not-affected">FIES 2023 snapshot — not affected by the period filter.</div>')
                shell.mini_card("Household Income", f"₱{row['income']:,.1f}k", "thousand pesos", "per family", tone="green")
                shell.mini_card("Household Expenditure", f"₱{row['expenditure']:,.1f}k", "thousand pesos", "per family", tone="gold")
                shell.mini_card("Household Savings", f"₱{row['savings']:,.1f}k", f"{row['savings_rate']:.1f}% of income",
                                "per family", tone="green")
                groups = fies[fies["decile"] != "All Income Groups"]
                lowest = groups.iloc[0]
                highest = groups.iloc[-1]
                if group == "All Income Groups":
                    text = (f"Across all families, {row['savings_rate']:.1f}% of income is saved on average. "
                            f"The bottom 10% of earners save {lowest['savings_rate']:.1f}% and the top 10% "
                            f"{highest['savings_rate']:.1f}%.")
                else:
                    who = (tokens.DECILE_SHORT[group].lower() if group in ("First Decile", "Tenth Decile")
                           else tokens.DECILE_SHORT[group] + " income group")
                    text = (f"Families in the {who} keep {row['savings_rate']:.1f}% of income after "
                            f"spending (₱{row['savings']:,.1f}k of ₱{row['income']:,.1f}k), compared with "
                            f"{overall['savings_rate']:.1f}% for all families.")
                shell.insight_card("Financial Insight", [("Savings after spending", text)])

    groups = fies[fies["decile"] != "All Income Groups"]
    with section_card("Income, Spending and Savings by Income Group",
                      "Average per family, " + area_label(area) + ". Families are ranked by income and split "
                      "into 10 equal groups.", right="FIES 2023", icon="chart"):
        if groups.empty:
            st.info("No FIES data available for the selected area.")
            md('<div class="pp-interp"><b>What this shows:</b> '
               'No FIES data available for the selected area.</div>')
        else:
            st.plotly_chart(group_bars(groups, group), config={"displayModeBar": False})
            caption = fies_caption(groups, group, area)
            md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')
    st.info(tokens.FIES_NOTE, icon=":material/info:")


render()