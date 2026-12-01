"""Screen 1: Dashboard."""

import pandas as pd
import streamlit as st

from app import theme
from app.ui import charts, queries, shell, tokens
from app.ui.components import ICONS, md, section_card, sparkline
from app.ui.layout import month_label, month_options, area_options, area_label
from backend import data

TREND_GROUPS = ["Food and non-alcoholic beverages", "Housing, water, electricity, gas and other fuels",
                "Transport", "Health"]

PERIODS = {"3M": 3, "6M": 6, "12M": 12, "3Y": 36, "5Y": 60, "All": None}

CATEGORY_ICONS = {
    "Food": ":material/restaurant:",
    "Alcohol and tobacco": ":material/wine_bar:",
    "Clothing": ":material/checkroom:",
    "Housing and utilities": ":material/home:",
    "Furnishings": ":material/chair:",
    "Health": ":material/medical_services:",
    "Transport": ":material/directions_bus:",
    "Communication": ":material/phone:",
    "Recreation": ":material/theater_comedy:",
    "Education": ":material/school:",
    "Restaurants and hotels": ":material/hotel:",
    "Financial": ":material/account_balance:",
    "Personal care": ":material/spa:",
}


def _clear_home_groups():
    st.session_state["home_groups"] = []
    st.session_state["home_selected"] = []


def _init_filter_state(latest_month):
    if "dash_area" not in st.session_state or st.session_state["dash_area"] not in area_options():
        st.session_state["dash_area"] = data.NATIONAL
    st.session_state["dash_latest_month"] = latest_month
    if "dash_period" not in st.session_state:
        st.session_state["dash_period"] = "12M"
    if "dash_asof" not in st.session_state:
        st.session_state["dash_asof"] = latest_month


def _filter_bar(months, latest_month):
    _init_filter_state(latest_month)

    # Stale-state safety: reset invalid stored values to defaults.
    if st.session_state["dash_period"] not in PERIODS:
        st.session_state["dash_period"] = "12M"
    if st.session_state["dash_asof"] not in months:
        st.session_state["dash_asof"] = latest_month

    with section_card(key="filters"):
        md('<div class="pp-filter-row">')

        c_region, c_asof, c_period = st.columns(
            [2.7, 2.0, 3.0], vertical_alignment="bottom")

        with c_region:
            md('<div class="pp-filter-label">Region</div>')
            area_opts = area_options()
            default_idx = area_opts.index(st.session_state["dash_area"]) if st.session_state["dash_area"] in area_opts else 0
            area = st.selectbox("Region", area_opts,
                                format_func=area_label,
                                index=default_idx, key="dash_area", label_visibility="collapsed")
        with c_asof:
            md('<div class="pp-filter-label">As of month</div>')
            asof = st.selectbox("As of month", months,
                                index=months.index(st.session_state["dash_asof"])
                                if st.session_state["dash_asof"] in months else len(months) - 1,
                                format_func=lambda m: f"{m:%b %Y}",
                                key="dash_asof", label_visibility="collapsed")
        with c_period:
            md('<div class="pp-filter-label">Period</div>')
            period = st.segmented_control("Period", list(PERIODS),
                                          default=st.session_state["dash_period"],
                                          key="dash_period", label_visibility="collapsed")

        md('</div>')

    return st.session_state["dash_period"], st.session_state["dash_asof"]


def _empty_state():
    md('<div class="pp-empty"><b>No data available</b> for the selected filters. '
       'Try adjusting the region or period.</div>')


def _snapshot(indicator, area, end):
    """Return (value, previous) at the given end month."""
    s = data.get_series(indicator, None, end, area=area)
    if s.empty:
        return None, None
    val = s["value"].iloc[-1]
    prev = s["value"].iloc[-2] if len(s) > 1 else val
    return val, prev


def summary_cards(latest, fies_all, area, asof):
    area_disp = area_label(area)
    cpi_val, cpi_prev = _snapshot("cpi", area, asof)
    infl_val, infl_prev = _snapshot("inflation", area, asof)
    power_val, power_prev = _snapshot("purchasing_power", area, asof)
    prev_month = asof - pd.DateOffset(months=1)
    cols = st.columns(4)
    with cols[0]:
        shell.kpi_card("Cost of Living Index", theme.format_value("cpi", cpi_val), "CPI", tone="green",
                       delta=f"{'▲' if cpi_val >= cpi_prev else '▼'} {abs(cpi_val - cpi_prev):.1f} pts",
                       bad=cpi_val > cpi_prev, flat=True,
                       spark=sparkline(data.get_series("cpi", None, asof, area)["value"].tail(6).tolist(), "#1F6B4A"),
                       foot=f"vs. {month_label(prev_month)}  ·  {area_disp}",
                       help="Consumer Price Index, 2018 = 100.")
    with cols[1]:
        shell.kpi_card("Inflation Rate", theme.format_value("inflation", infl_val), "%", tone="deep",
                       delta=f"{'▲' if infl_val >= infl_prev else '▼'} {abs(infl_val - infl_prev):.1f} pts",
                       bad=infl_val > infl_prev, flat=True,
                       spark=sparkline(data.get_series("inflation", None, asof, area)["value"].tail(6).tolist(), "#F0A92E"),
                       foot="vs. last month",
                       help="How much higher prices are than in the same month a year earlier.")
    with cols[2]:
        shell.kpi_card("Peso Purchasing Power", theme.format_value("purchasing_power", power_val), "₱", tone="gold",
                       delta=f"{'▲' if power_val >= power_prev else '▼'} {abs(power_val - power_prev):.2f}",
                       bad=power_val < power_prev, flat=True,
                       spark=sparkline(data.get_series("purchasing_power", None, asof, area)["value"].tail(6).tolist(), "#F2762E"),
                       foot="vs. last month",
                       help=f"Today's peso buys what about {power_val * 100:.0f} centavos bought in 2018.")
    with cols[3]:
        shell.kpi_card("Average Household Spending", f"₱{fies_all['expenditure']:,.1f}k", "₱", tone="sage", flat=True,
                       help="From the 2023 Family Income and Expenditure Survey.",
                       foot="FIES 2023 snapshot  ·  Not affected by filters")


def price_trend_card(labels, period, asof, area):
    with section_card("Price Trend (Selected Categories)",
                      f"Consumer Price Index by household necessity — last {period}", icon="chart"):
        # Guard: fix stale selection BEFORE the chip widget is created.
        if "home_selected" not in st.session_state:
            st.session_state["home_selected"] = [g for g in TREND_GROUPS if g in labels]
        selected = st.session_state["home_selected"]
        valid_selected = [g for g in selected if g in labels]
        if valid_selected != selected:
            st.session_state["home_selected"] = valid_selected
        selected = valid_selected

        full_to_display = {g: f"{CATEGORY_ICONS[theme.CATEGORY_SHORT[g]]} {theme.CATEGORY_SHORT[g]}" for g in labels}
        display_to_full = {v: k for k, v in full_to_display.items()}
        default_opts = [full_to_display[g] for g in selected]

        # Set the widget key before the widget is created (never after).
        st.session_state["home_groups"] = default_opts

        chosen_opts = st.pills("Categories", list(full_to_display.values()),
                               key="home_groups", selection_mode="multi", label_visibility="collapsed")
        chosen = [display_to_full[o] for o in chosen_opts if o in display_to_full] if chosen_opts else []
        st.session_state["home_selected"] = chosen
        chosen = st.session_state["home_selected"]

        c_count, c_clear = st.columns([6, 1], vertical_alignment="center")
        c_count.caption(f"{len(chosen)} of {len(labels)} categories selected")
        with c_clear:
            md('<div class="pp-filter-reset">')
            if st.button("Clear all", key="clear_home_groups", on_click=_clear_home_groups):
                pass
            md('</div>')

        if not chosen:
            st.info("Choose at least one category to see its price trend.")
            return
        items = data.list_categories().set_index("label")["item"]
        p_end = asof
        p_start = None if PERIODS[period] is None else asof - pd.DateOffset(months=PERIODS[period] - 1)
        frame = pd.DataFrame({g: data.get_series("cpi", p_start, p_end, area, item=items[g])
                              .set_index("date")["value"] for g in chosen})
        if frame.empty or frame.dropna(how="all").empty:
            _empty_state()
            return
        if len(frame) < 2:
            st.info("Not enough data points to show a trend line.")
            return
        colors = {g: theme.CATEGORY_COLORS.get(g, theme.ACTUAL_COLOR) for g in chosen}
        st.plotly_chart(charts.time_series_figure(frame, colors=colors, y_title="CPI (2018 = 100)",
                                                  hover=".1f", height=300),
                        config={"displayModeBar": False})


def savings_card(asof):
    with section_card("Savings by Household Income Group",
                      "Share of income saved, FIES 2023 (bottom 10% to top 10% of earners)", icon="house"):
        md('<div class="pp-not-affected">FIES is a 2023 snapshot — not affected by region or date filters.</div>')
        area = st.session_state["dash_area"]
        groups = data.get_fies_by_decile(area)
        groups = groups.query("decile != 'All Income Groups'")
        if groups.empty:
            _empty_state()
            return
        labels = [tokens.DECILE_SHORT[d] for d in groups["decile"]]
        values = groups["savings_rate"].tolist()
        top_share = max(values)
        bottom_share = min(values)
        md(f'<div class="pp-takeaway">Families in the top 10% save about {top_share:.1f}% of income, versus '
           f'{bottom_share:.1f}% for the bottom 10%.</div>')
        order = sorted(range(len(values)), key=lambda i: values[i])
        greens = ["#dbeae0", "#c4dfca", "#aed4b4", "#98c99e", "#82be88", "#6cb372", "#56a85c", "#3f9d46", "#1f6b4a"]
        colors = [""] * len(values)
        for pos, i in enumerate(order):
            colors[i] = greens[min(pos, len(greens) - 1)]
        st.plotly_chart(charts.banded_column_figure(labels, values, suffix="%", height=300, colors=colors),
                        config={"displayModeBar": False})


def regional_card(area, asof):
    with section_card("Cost of Living by Region",
                      f"Consumer Price Index, {month_label(asof)}", icon="pin"):
        if area == data.NATIONAL:
            ranking = data.get_regional_comparison("cpi", date=asof, regions=None)
            show_all = st.toggle("Show all regions", key="reg_show_all", value=False)
            view = ranking if show_all else pd.concat([ranking.head(5), ranking.tail(5)])
            labels = view["region"].str.replace(r"\s*\(.*\)", "", regex=True).tolist()
            values = view["value"].tolist()
        else:
            ranking = data.get_regional_comparison("cpi", date=asof, regions=[area])
            labels = [area]
            values = ranking["value"].tolist() if not ranking.empty else []
            show_all = False
        if not values:
            _empty_state()
            return
        order = sorted(range(len(values)), key=lambda i: values[i])
        n = len(values)
        colors = [""] * n
        for pos, i in enumerate(order):
            if pos < n / 3:
                colors[i] = "#1F6B4A"
            elif pos < 2 * n / 3:
                colors[i] = "#F0A92E"
            else:
                colors[i] = "#E4572E"
        fig = charts.ranked_bar_figure(labels, values,
                                       reference=ranking.attrs.get("national"),
                                       hover=".1f", height=420)
        fig.update_traces(marker_color=colors)
        fig.update_yaxes(tickfont=dict(size=12))
        md('<div class="pp-legend">' + "".join(
            f'<span><i style="background:{c}"></i>{n}</span>'
            for c, n in [("#1F6B4A", "Lower cost"), ("#F0A92E", "Mid-range"), ("#E4572E", "Higher cost")]
        ) + '</div>')
        st.plotly_chart(fig, config={"displayModeBar": False})


def top_increases_card(area, asof):
    with section_card("Top 5 Price Increases (1 Month)", "Household necessities with the biggest CPI rise", icon="wallet"):
        de = data.get_date_range("cpi")[1]
        try:
            changes = queries.get_category_changes(1, date=asof, area=area)
        except ValueError:
            changes = queries.get_category_changes(1, date=de, area=area)
        rows = changes.head(5)
        if rows.empty:
            _empty_state()
            return
        md('<div class="pp-top-header"><span>Category</span><span style="text-align:right">CPI</span>'
           '<span style="text-align:right">Change</span></div>')
        items = ""
        for _, r in rows.iterrows():
            tone = "red" if r["change_pct"] >= 0 else "green"
            arrow = "▲" if r["change_pct"] >= 0 else "▼"
            items += (
                f'<div class="pp-top-row">'
                f'<span class="pp-name">{shell.esc(r["label"])}</span>'
                f'<span class="pp-cpi">{r["value"]:.1f}</span>'
                f'<span class="pp-change {tone}">{arrow} {abs(r["change_pct"]):.1f}%</span>'
                f'</div>'
            )
        md(items)
        st.caption(f"{month_label(changes.attrs['start'])} to {month_label(changes.attrs['end'])}.")


def insights_card(latest, top, ranking, area, asof):
    power = latest["purchasing_power"]
    hi, lo = ranking.iloc[0], ranking.iloc[-1]
    de = data.get_date_range("cpi")[1]
    try:
        changes = queries.get_category_changes(1, date=asof, area=area)
    except ValueError:
        changes = queries.get_category_changes(1, date=de, area=area)
    top_month = changes.iloc[0] if not changes.empty else None
    rows = [
        ("red", "Rising prices in " + top["label"],
         f"Year-on-year inflation is {top['inflation']:.1f}%, against {top['all_items_inflation']:.1f}% for all items. "
         + (f"This month {top_month['label']} rose most ({top_month['change_pct']:+.1f}%)."
            if top_month is not None else "")),
        ("amber", "Purchasing power " + ("declined" if power["change"] < 0 else "held or improved"),
         f"The peso's purchasing power is {power['value']:.2f}, {power['change']:+.2f} from last month."),
        ("blue", "Regional differences",
         f"CPI is highest in {hi['region']} ({hi['value']:.1f}) and lowest in {lo['region']} ({lo['value']:.1f})."),
    ]
    with section_card("Key Insights", icon="bulb"):
        items = ""
        for tone, head, body in rows:
            items += (
                f'<div class="pp-insight-row pp-insight-{tone}">'
                f'<span class="pp-insight-icon">{ICONS["trend" if tone == "red" else "house" if tone == "amber" else "pin"]}</span>'
                f'<div class="pp-insight-body">'
                f'<div class="pp-insight-headline">{shell.esc(head)}</div>'
                f'<div class="pp-insight-desc">{shell.esc(body)}</div>'
                f'</div></div>'
        )
        md(items)
        if st.button("View detailed report", key="insight_view_report"):
            st.switch_page("pages/reports.py")
        st.caption("Generated automatically from the latest PSA data.")


def forecast_card(latest):
    with section_card("Forecast (Next 3 Months)", "CPI forecast from the selected model, with 95% range", icon="trend"):
        forecast = data.get_forecast("cpi", 3)
        history = data.get_series("cpi", start=forecast["date"].iloc[0] - pd.DateOffset(months=12))
        info = data.get_model_info()
        st.plotly_chart(charts.forecast_figure(history, forecast, "cpi", info["final_model"]),
                        config={"displayModeBar": False})
        pp = data.get_forecast("purchasing_power", 3).iloc[-1]
        now = latest["purchasing_power"]["value"]
        arrow = "▲" if pp["forecast"] >= now else "▼"
        tone = "good" if pp["forecast"] >= now else "bad"
        md(f'<div style="display:flex;align-items:baseline;gap:8px">'
           f'<div style="font-size:20px;font-weight:800;color:var(--ink)">{pp["forecast"]:.2f}</div>'
           f'<span class="pp-d {tone}">{arrow} {abs(pp["forecast"] / now - 1) * 100:.1f}%</span>'
           f'</div>'
           f'<div class="pp-chart-note">Projected purchasing power vs {month_label(latest["purchasing_power"]["date"])}.</div>')


def render():
    months = month_options("cpi")
    latest_month = months[-1]
    latest_month_name = latest_month.strftime("%B %Y")

    latest = data.get_latest(data.NATIONAL)
    fies = data.get_fies_by_decile()
    fies_all = fies.query("decile == 'All Income Groups'").iloc[0] if not fies.empty else None
    top = data.get_top_category(area=data.NATIONAL)
    ranking = data.get_regional_comparison("cpi")

    badge = f'<span class="pp-data-badge">Data as of {month_label(latest["cpi"]["date"])}</span>'
    shell.page_header(shell.greeting(),
                      "Here's the latest cost of living and purchasing power insights for Filipino households.",
                      badge)

    period, asof = _filter_bar(months, latest_month)
    area = st.session_state["dash_area"]

    latest = data.get_latest(area)
    fies = data.get_fies_by_decile(area)
    fies_all = fies.query("decile == 'All Income Groups'").iloc[0] if not fies.empty else None
    top = data.get_top_category(date=asof, area=area)
    ranking = data.get_regional_comparison("cpi", date=asof,
                                           regions=None if area == data.NATIONAL else [area])

    with section_card("At a glance", "Latest cost-of-living and purchasing power indicators.", icon="chart"):
        summary_cards(latest, fies_all, area, asof)
    labels = list(data.list_categories()["label"])
    price_trend_card(labels, period, asof, area)
    forecast_card(latest)
    region_col, top5_col = st.columns(2)
    with region_col:
        regional_card(area, asof)
    with top5_col:
        top_increases_card(area, asof)
    save_col, insight_col = st.columns(2)
    with save_col:
        savings_card(asof)
    with insight_col:
        insights_card(latest, top, ranking, area, asof)


render()
