"""Screen 1: Dashboard.

Layout order (top to bottom):
    1. Greeting banner with the "Data as of" badge.
    2. "At a glance" KPI cards (Cost of Living Index, Inflation Rate,
       Peso Purchasing Power, Average Household Spending).
    3. Filter panel: Region, As of month, Period (3M / 6M / 12M / 3Y / 5Y / All).
    4. Price Trend chart with working category chips.

The cards and the chart depend on the Region / As of month filters, but
Streamlit runs top to bottom. To keep the new order without one-step-behind
values, we reserve empty container slots for the cards and the chart, run the
filter panel, then fill both slots once the filter values exist. Everything is
filled within the same run, so there is no flicker and no stale data.

All charts, cards, and captions are built from rows stored in the database
through backend/data.py. No generated, interpolated, or resampled values.
"""

import pandas as pd
import streamlit as st

from app import theme
from app.ui import charts, queries, shell, tokens
from app.ui.components import ICONS, md, section_card, sparkline, esc, period_dropdown
from app.ui.interpret import (
    price_trend_caption,
    forecast_caption,
    forecast_origin_note,
    forecast_staleness_note,
    regional_caption,
    savings_caption,
)
from app.ui.layout import month_label, month_options, area_options, area_label
from backend import data

# ── Category chips ──────────────────────────────────────────────────────────
# One clear mapping: short chip name (what the user clicks) -> full PSA
# category label stored in the data. This is the single place where naming
# mismatches (spelling, capitalization, "and" vs "&", extra spaces) are fixed.
CHIP_TO_FULL = {
    "Food": "Food and non-alcoholic beverages",
    "Alcohol and tobacco": "Alcoholic beverages and tobacco",
    "Clothing": "Clothing and footwear",
    "Housing and utilities": "Housing, water, electricity, gas and other fuels",
    "Furnishings": "Furnishings, household equipment and maintenance",
    "Health": "Health",
    "Transport": "Transport",
    "Communication": "Information and communication",
    "Recreation": "Recreation, sport and culture",
    "Education": "Education services",
    "Restaurants and hotels": "Restaurants and accommodation services",
    "Financial": "Financial services",
    "Personal care": "Personal care and miscellaneous goods and services",
}

# Chips are rendered in PSA code order (01-13). That keeps the per-chip CSS
# colours (nth-child 1-13) aligned with theme.CATEGORY_COLORS, so a chip's
# colour matches its line.
CHIPS = list(CHIP_TO_FULL)
DEFAULT_CHIPS = ["Food", "Housing and utilities", "Transport"]

# Friendly label for the period used in the chart subtitle.
PERIOD_LABELS = {
    "3M": "last 3 months",
    "6M": "last 6 months",
    "12M": "last 12 months",
    "3Y": "last 3 years",
    "5Y": "last 5 years",
    "All": "all available months",
}

# Monthly tick spacing per period for the x-axis (no weekly labels).
PERIOD_DTICK = {
    "3M": "M1",
    "6M": "M1",
    "12M": "M1",
    "3Y": "M6",
    "5Y": "M6",
    "All": "M12",
}

PERIODS = {"3M": 3, "6M": 6, "12M": 12, "3Y": 36, "5Y": 60, "All": None}


def _clear_chips():
    """Callback: empty the chip selection. Runs before the page redraws."""
    st.session_state["dash_chips"] = []


def _select_all_chips():
    """Callback: select every chip. Runs before the page redraws."""
    st.session_state["dash_chips"] = CHIPS.copy()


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

    if st.session_state["dash_period"] not in PERIODS:
        st.session_state["dash_period"] = "12M"
    if st.session_state["dash_asof"] not in months:
        st.session_state["dash_asof"] = latest_month

    with section_card(key="filters"):
        md('<div class="pp-filter-row">')

        c_region, c_asof, c_period = st.columns(
            [2.7, 2.0, 3.0], vertical_alignment="top")

        with c_region:
            md('<div class="pp-filter-label">Region</div>')
            area_opts = area_options()
            default_idx = area_opts.index(st.session_state["dash_area"]) if st.session_state["dash_area"] in area_opts else 0
            st.selectbox("Region", area_opts,
                         format_func=area_label,
                         index=default_idx, key="dash_area", label_visibility="collapsed")
        with c_asof:
            md('<div class="pp-filter-label">As of month</div>')
            st.selectbox("As of month", months,
                         index=months.index(st.session_state["dash_asof"])
                         if st.session_state["dash_asof"] in months else len(months) - 1,
                         format_func=lambda m: f"{m:%b %Y}",
                         key="dash_asof", label_visibility="collapsed")
        with c_period:
            md('<div class="pp-filter-label">Period</div>')
            period = period_dropdown("dash_period", default="12M")

        md('</div>')

    return (
        period,
        st.session_state["dash_asof"],
        st.session_state["dash_area"],
    )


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
        shell.kpi_card("Inflation Rate", theme.format_value("inflation", infl_val), "%", tone="green",
                       delta=f"{'▲' if infl_val >= infl_prev else '▼'} {abs(infl_val - infl_prev):.1f} pts",
                       bad=infl_val > infl_prev, flat=True,
                       spark=sparkline(data.get_series("inflation", None, asof, area)["value"].tail(6).tolist(), "#F0A92E"),
                       foot="vs. last month",
                       help="How much higher prices are than in the same month a year earlier.")
    with cols[2]:
        shell.kpi_card("Peso Purchasing Power", theme.format_value("purchasing_power", power_val), "₱", tone="green",
                       delta=f"{'▲' if power_val >= power_prev else '▼'} {abs(power_val - power_prev):.2f}",
                       bad=power_val < power_prev, flat=True,
                       spark=sparkline(data.get_series("purchasing_power", None, asof, area)["value"].tail(6).tolist(), "#F2762E"),
                       foot="vs. last month",
                       help=f"Today's peso buys what about {power_val * 100:.0f} centavos bought in 2018.")
    with cols[3]:
        shell.kpi_card("Average Household Spending", f"₱{fies_all['expenditure']:,.1f}k", "₱", tone="green", flat=True,
                       help="From the 2023 Family Income and Expenditure Survey.",
                       foot="FIES 2023 snapshot  ·  Not affected by filters")


def price_trend_card(period, asof, area):
    """Price trend chart with fully working category chips.

    ``st.session_state["dash_chips"]`` is the single source of truth for the
    selection. It is initialized once before the pill widget is created and is
    never reassigned after the widget is drawn (that would raise
    StreamlitWidgetAlreadyInstantiatedError). The pill widget only displays and
    reports clicks; its return value is read directly as the current selection.
    Callbacks for "Clear all" / "Select all" modify ``dash_chips`` before the
    page redraws, so chips, counter, and chart always agree on the same rerun.
    """
    chip_set = set(CHIPS)

    # Initialize chip selection once, before any widget is created. Never
    # overwrites the user's choices on later reruns.
    if "dash_chips" not in st.session_state:
        st.session_state["dash_chips"] = [c for c in DEFAULT_CHIPS if c in chip_set]

    with section_card("Price Trend (Selected Categories)",
                      f"Consumer Price Index by household necessity — {PERIOD_LABELS[period]}",
                      icon="chart"):
        # Plain chip names as option values so they match session_state and
        # Streamlit can check/uncheck them correctly. Coloured dots come from
        # the per-chip CSS (nth-child 1-13), matching the line colours.
        # NOTE: we never write to st.session_state["dash_chips"] after this
        # line in this run — that would crash.
        chosen_opts = st.pills("Categories", CHIPS,
                               selection_mode="multi",
                               key="dash_chips", label_visibility="collapsed")
        chosen = chosen_opts if chosen_opts else []

        c_count, c_buttons = st.columns([4, 2], vertical_alignment="center")
        c_count.caption(f"{len(chosen)} of {len(CHIPS)} categories selected")
        with c_buttons:
            md('<div class="pp-chip-actions" style="display:flex;gap:8px;justify-content:flex-end">')
            b_clear, b_all = st.columns(2)
            with b_clear:
                if st.button("Clear all", key="clear_home_groups", on_click=_clear_chips,
                             use_container_width=True):
                    pass
            with b_all:
                if st.button("Select all", key="select_all_home_groups", on_click=_select_all_chips,
                             use_container_width=True):
                    pass
            md('</div>')

        if not chosen:
            st.info("Select at least one category to see the price trend.")
            md('<div class="pp-interp"><b>What this shows:</b> '
               'Select at least one category to see the price trend.</div>')
            return

        items = data.list_categories().set_index("label")["item"]
        p_end = asof
        p_start = None if PERIODS[period] is None else asof - pd.DateOffset(months=PERIODS[period] - 1)

        # Load one series per selected chip. A category with no data for the
        # chosen region/period is skipped with a note instead of crashing.
        series = {}
        skipped = []
        for chip in chosen:
            full = CHIP_TO_FULL[chip]
            if full not in items.index:
                skipped.append(chip)
                continue
            try:
                s = data.get_series("cpi", p_start, p_end, area, item=items[full])
            except ValueError:
                skipped.append(chip)
                continue
            if s.empty:
                skipped.append(chip)
                continue
            series[chip] = s.set_index("date")["value"]

        if not series:
            name = ", ".join(skipped) if skipped else "the selected filters"
            st.info(f"No CPI data for {name} in the selected region and period.")
            md(f'<div class="pp-interp"><b>What this shows:</b> '
               f'No CPI data for {name} in the selected region and period.</div>')
            return
        if skipped:
            md(f'<div class="pp-chart-note"><b>Note:</b> no data for {", ".join(skipped)} '
               f'in the selected region/period — skipped.</div>')

        frame = pd.DataFrame(series)
        if len(frame) < 2:
            st.info("Not enough data points to show a trend line.")
            md('<div class="pp-interp"><b>What this shows:</b> '
               'Not enough data points to show a trend line.</div>')
            return
        colors = {chip: theme.CATEGORY_COLORS[CHIP_TO_FULL[chip]] for chip in frame.columns}
        fig = charts.time_series_figure(frame, colors=colors, y_title="CPI (2018 = 100)",
                                        hover=".1f", height=300)
        fig.update_layout(showlegend=True)
        # Force month labels on the x-axis — no weekly ticks, one point per
        # stored month, no resampling.
        fig.update_xaxes(tickformat="%b %Y", dtick=PERIOD_DTICK[period])
        st.plotly_chart(fig, config={"displayModeBar": False})

        # Interpretation caption built from the real plotted numbers.
        caption = price_trend_caption(chosen, series, PERIOD_LABELS[period], area)
        md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')


def savings_card(asof):
    with section_card("Savings by Household Income Group",
                      "Share of income saved, FIES 2023 (bottom 10% to top 10% of earners)", icon="house"):
        md('<div class="pp-not-affected">FIES is a 2023 snapshot — not affected by region or date filters.</div>')
        area = st.session_state["dash_area"]
        groups = data.get_fies_by_decile(area)
        groups = groups.query("decile != 'All Income Groups'")
        if groups.empty:
            _empty_state()
            md('<div class="pp-interp"><b>What this shows:</b> '
               'No savings data available for the selected area.</div>')
            return
        labels = [tokens.DECILE_SHORT[d] for d in groups["decile"]]
        values = groups["savings_rate"].tolist()
        order = sorted(range(len(values)), key=lambda i: values[i])
        greens = ["#dbeae0", "#c4dfca", "#aed4b4", "#98c99e", "#82be88", "#6cb372", "#56a85c", "#3f9d46", "#1f6b4a"]
        colors = [""] * len(values)
        for pos, i in enumerate(order):
            colors[i] = greens[min(pos, len(greens) - 1)]
        st.plotly_chart(charts.banded_column_figure(labels, values, suffix="%", height=300, colors=colors),
                        config={"displayModeBar": False})
        caption = savings_caption(groups, area)
        md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')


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
            view = ranking
            labels = [area]
            values = ranking["value"].tolist() if not ranking.empty else []
            show_all = False
        if not values:
            _empty_state()
            md('<div class="pp-interp"><b>What this shows:</b> '
               'No regional data available for the selected indicator and month.</div>')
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
        # Force month label for the single date shown.
        fig.update_xaxes(tickformat="%b %Y")
        st.plotly_chart(fig, config={"displayModeBar": False})
        md('<div class="pp-legend">' + "".join(
            f'<span><i style="background:{c}"></i>{n}</span>'
            for c, n in [("#1F6B4A", "Lower cost"), ("#F0A92E", "Mid-range"), ("#E4572E", "Higher cost")]
        ) + '</div>')

        # Interpretation caption — CPI-specific wording.
        selected_region = view["region"].iloc[0] if not view.empty else area
        caption = regional_caption(ranking, "cpi", selected_region, month_label(asof))
        md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')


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


def forecast_card(latest, period, area):
    with section_card("Forecast (Next 3 Months)", f"CPI forecast from the selected model, with 95% range — {PERIOD_LABELS[period]}", icon="trend"):
        forecast = data.get_forecast("cpi", 3, area=area)
        if forecast.empty:
            st.info("No forecast data available. Run the forecasting pipeline to generate projections.")
            md('<div class="pp-interp"><b>What this shows:</b> '
               'No forecast data available. Run the forecasting pipeline to generate projections.</div>')
            return
        hist_start = None if PERIODS[period] is None else forecast["date"].iloc[0] - pd.DateOffset(months=PERIODS[period] - 1)
        history = data.get_series("cpi", start=hist_start, area=area)
        info = data.get_model_info(area)
        final_model = info["final_model"]
        fig = charts.forecast_figure(history, forecast, "cpi", final_model)
        fig.update_xaxes(tickformat="%b %Y", dtick=PERIOD_DTICK[period], showgrid=False)
        st.plotly_chart(fig, config={"displayModeBar": False})

        # Forecast origin note (neutral).
        origin_note = forecast_origin_note(forecast["date"].iloc[0])
        if origin_note:
            md(f'<div class="pp-chart-note">{origin_note}</div>')

        # Staleness warning (stronger) when CSV origin is older than latest DB data.
        latest_db = data.get_date_range("cpi")[1]
        origin_date = pd.Timestamp(forecast["date"].iloc[0])
        staleness = forecast_staleness_note(origin_date, latest_db)
        if staleness:
            md(f'<div style="background:#fff3cd;border:1px solid #ffd179;border-radius:8px;padding:0.5rem;margin-top:0.5rem">'
               f'<span style="color:#856404;font-size:11px">{staleness}</span></div>')

        caption = forecast_caption("cpi", history, forecast, 3, final_model)
        md(f'<div class="pp-interp"><b>What this shows:</b> {esc(caption)}</div>')

        pp = data.get_forecast("purchasing_power", 3, area=area).iloc[-1]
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

    # ── 1. Greeting banner (stays at the very top, "Data as of" included) ──
    shell.page_header(shell.greeting(),
                      "Here's the latest cost of living and purchasing power insights for Filipino households.",
                      f'<span class="pp-data-badge">Data as of {month_label(latest_month)}</span>')

    # ── 2. Reserved slot for the "At a glance" cards ──
    cards_slot = st.container()

    # ── 3. Filter panel ──
    period, asof, area = _filter_bar(months, latest_month)

    # ── 4. Reserved slot for the Price Trend chart ──
    chart_slot = st.container()

    # Data for the selected area / as-of month.
    latest = data.get_latest(area)
    fies = data.get_fies_by_decile(area)
    fies_all = fies.query("decile == 'All Income Groups'").iloc[0] if not fies.empty else None
    top = data.get_top_category(date=asof, area=area)
    ranking = data.get_regional_comparison("cpi", date=asof,
                                           regions=None if area == data.NATIONAL else [area])

    # Fill the reserved slots now that the filter values exist.
    with cards_slot:
        with section_card("At a glance", "Latest cost-of-living and purchasing power indicators.", icon="chart"):
            summary_cards(latest, fies_all, area, asof)

    with chart_slot:
        price_trend_card(period, asof, area)

    # Remaining sections (unchanged content and order).
    forecast_card(latest, period, area)

    # ── Early-warning alert for selected region ──
    ew = data.get_early_warning(area, horizon=3)
    status_colors = {
        "above_target": ("#E4572E", "Above target"),
        "within_target": ("#1F6B4A", "Within target"),
        "below_target": ("#F0A92E", "Below target"),
        "no_data": ("#6B7A72", "No data"),
    }
    color, label = status_colors.get(ew["status"], ("#6B7A72", "No data"))
    pill_tone = {"above_target": "red", "within_target": "green", "below_target": "amber", "no_data": ""}.get(ew["status"], "")
    with section_card(f"Early-warning: expected inflation (next 3 months)", f"Bangko Sentral target band: {ew['thresholds'][0]:.0f}–{ew['thresholds'][1]:.0f}%", icon="bulb"):
        if ew["status"] == "no_data":
            st.info("No forecast data available for early-warning classification.")
        else:
            mean_inf = ew["mean_inflation"]
            md(f'<span class="pp-pill {pill_tone}" style="font-size:16px;font-weight:800">{esc(label)}</span>'
               f'<div style="font-size:20px;font-weight:800">{mean_inf:.1f}%</div>')
            md(f'<div class="pp-chart-note">Expected average inflation over the next 3 months for {area_label(area)}. '
               f'Above {ew["thresholds"][1]:.0f}% = above target; {ew["thresholds"][0]:.0f}–{ew["thresholds"][1]:.0f}% = within target; '
               f'below {ew["thresholds"][0]:.0f}% = below target.</div>')

    # ── Regions to watch ──
    watch = data.get_regions_to_watch(horizon=3)
    with section_card("Regions to watch", "Regions ranked by expected inflation over the next 3 months.", icon="groups"):
        if not watch:
            st.info("No regional forecast data available.")
        else:
            rows = ""
            for i, r in enumerate(watch[:10], 1):
                tone = "red" if r["status"] == "above_target" else ("green" if r["status"] == "within_target" else "amber")
                rows += (f'<div style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid #eef4ef">'
                         f'<span><b>{i}.</b> {shell.esc(r["area"])}</span>'
                         f'<span class="pp-d {tone}">{r["mean_inflation"]:.1f}%</span></div>')
            md(rows)
            md(f'<div class="pp-chart-note">Forecasts are more reliable for one to three months than for longer horizons '
               f'(see error-by-horizon results on the Forecasting page).</div>')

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
