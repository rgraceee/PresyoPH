"""Screen: Budget Check — decision support for household cost coverage.

All figures and captions are built from rows stored in the database
through backend/data.py (FIES 2023 + CPI) plus the stored CPI forecast.
No made-up numbers.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import theme
from app.ui import charts, shell
from app.ui.components import ICONS, md, section_card, themed_figure, esc
from app.ui.layout import month_label, month_options, area_options, area_label
from app.ui.interpret import budget_caption
from backend import data, sources

PERIOD_OPTS = [1, 2, 3]
BUDGET_TYPE_OPTS = ["Per month", "Total for the period"]
AVG_HOUSEHOLD_SIZE = 4


def _init_state():
    defaults = {
        "bc_region": data.NATIONAL,
        "bc_budget": 0.0,
        "bc_budget_type": "Total for the period",
        "bc_period": 1,
        "bc_household_size": AVG_HOUSEHOLD_SIZE,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _reset():
    st.session_state["bc_region"] = data.NATIONAL
    st.session_state["bc_budget"] = 0.0
    st.session_state["bc_budget_type"] = "Total for the period"
    st.session_state["bc_period"] = 1
    st.session_state["bc_household_size"] = AVG_HOUSEHOLD_SIZE
    st.rerun()


def _safe_index(options, value, fallback=0):
    try:
        return options.index(value)
    except (ValueError, TypeError):
        return fallback


def render():
    shell.page_header("Budget Check",
                      "See whether a household budget can cover expected costs for the next months.")

    months = month_options("cpi")
    latest_month = months[-1]

    _init_state()
    # Stale-state safety before widgets are created.
    if st.session_state["bc_region"] not in area_options():
        st.session_state["bc_region"] = data.NATIONAL
    if st.session_state["bc_period"] not in PERIOD_OPTS:
        st.session_state["bc_period"] = 1
    if st.session_state["bc_budget_type"] not in BUDGET_TYPE_OPTS:
        st.session_state["bc_budget_type"] = "Total for the period"
    if not isinstance(st.session_state["bc_household_size"], (int, float)) \
            or st.session_state["bc_household_size"] < 1 or st.session_state["bc_household_size"] > 8:
        st.session_state["bc_household_size"] = AVG_HOUSEHOLD_SIZE

    # ── Input bar: row one ──────────────────────────────────────────
    with section_card("Set your budget", "Region, household size, and how long the budget needs to last.",
                      icon="wallet"):
        md('<div class="pp-filter-row">')
        c_region, c_size, c_period = st.columns(
            [2.6, 1.6, 1.8], vertical_alignment="bottom")

        with c_region:
            md('<div class="pp-filter-label">Region</div>')
            area_opts = area_options()
            area = st.selectbox("Region", area_opts,
                                format_func=area_label,
                                index=_safe_index(area_opts, st.session_state["bc_region"]),
                                key="bc_region", label_visibility="collapsed")
        with c_size:
            md('<div class="pp-filter-label">Household size</div>')
            hsize = st.number_input("Household size", min_value=1, max_value=8, step=1,
                                    value=int(st.session_state["bc_household_size"]),
                                    key="bc_household_size", label_visibility="collapsed")
        with c_period:
            md('<div class="pp-filter-label">Period</div>')
            period = st.segmented_control("Months", PERIOD_OPTS,
                                          default=st.session_state["bc_period"],
                                          key="bc_period", label_visibility="collapsed")
        md('</div>')

    # ── Input bar: row two ──────────────────────────────────────────
    with section_card(key="bc_inputs_row2"):
        md('<div class="pp-filter-row">')
        c_budget, c_type, c_reset = st.columns(
            [2.8, 2.2, 1.0], vertical_alignment="bottom")

        with c_budget:
            md('<div class="pp-filter-label">Budget (₱)</div>')
            budget = st.number_input("Budget", min_value=0.0, step=0.0, format="%.0f",
                                     value=float(st.session_state["bc_budget"]),
                                     key="bc_budget", label_visibility="collapsed")
        with c_type:
            md('<div class="pp-filter-label">Budget type</div>')
            btype = st.segmented_control("Budget type", BUDGET_TYPE_OPTS,
                                         default=st.session_state["bc_budget_type"],
                                         key="bc_budget_type", label_visibility="collapsed")
        with c_reset:
            md('<div class="pp-filter-reset">')
            if st.button("Reset", key="bc_reset", on_click=_reset):
                pass
            md('</div>')
        md('</div>')

    area = st.session_state["bc_region"]
    budget = float(st.session_state["bc_budget"])
    btype = st.session_state["bc_budget_type"]
    period = int(st.session_state["bc_period"])
    hsize = int(st.session_state["bc_household_size"])

    if budget <= 0:
        md('<div class="pp-empty"><b>Enter a budget greater than zero</b> to see the results.</div>')
        md('<div class="pp-chart-note"><b>How this was estimated:</b> '
           f'FIES 2023 average household spending '
           f"{'(national figure used for ' + area_label(area) + ')' if area != data.NATIONAL else ''}; "
           f"CPI adjustment from {sources.FIES_YEAR} to {month_label(latest_month)} "
           f"using {area_label(area)} CPI; household size {hsize} vs average {AVG_HOUSEHOLD_SIZE}; "
           f"months 2–3 grown by the CPI forecast.</div>")
        md('<div class="pp-chart-note">This is an estimate based on average households, not a guarantee of '
           'your actual costs.</div>')
        return

    result = data.estimate_budget(area, budget, btype, period, hsize)
    if "error" in result:
        md(f'<div class="pp-empty"><b>{result["error"]}</b></div>')
        return

    # ── Verdict card with coverage gauge ────────────────────────────
    ratio = result["ratio"]
    cap_ratio = min(ratio, 1.5)
    zones = [
        ("Short", "#E4572E", 0.0, 0.90),
        ("Tight", "#F0A92E", 0.90, 1.10),
        ("Comfortable", "#1F6B4A", 1.10, 1.50),
    ]
    gauge_html = '<div style="height:28px;border:1px solid #E8EEE9;border-radius:14px;'
    gauge_html += 'overflow:hidden;margin-top:8px;position:relative">'
    for label, color, lo, hi in zones:
        width = (hi - lo) / 1.5 * 100
        left = lo / 1.5 * 100
        gauge_html += (f'<div style="position:absolute;left:{left}%;top:0;width:{width}%;height:100%;'
                       f'background:{color};opacity:0.12"></div>')
        gauge_html += (f'<div style="position:absolute;left:{left}%;top:100%;font-size:10px;'
                       f'color:#6B7A72;white-space:nowrap">{label}</div>')
    # marker
    marker_left = cap_ratio / 1.5 * 100
    gauge_html += (f'<div style="position:absolute;left:{min(marker_left,99)}%;top:-8px;width:4px;height:44px;'
                   f'background:{result["verdict_color"]};border-radius:2px;z-index:2"></div>')
    gauge_html += '<div style="position:relative;z-index:2;height:100%"></div>'
    gauge_html += '</div>'
    pct_text = f"{ratio * 100:.0f}%"
    cap_text = f"Your budget covers {ratio * 100:.0f}% of the estimated cost for {period} month(s)."

    with section_card("Verdict", f"Result for {area_label(area)} — {period} month(s)", icon="chart"):
        md(f'<div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">'
           f'<span style="display:inline-flex;align-items:center;gap:6px;padding:8px 16px;'
           f'border-radius:999px;background:#E6F2EA;border:1px solid {result["verdict_color"]};'
           f'color:{result["verdict_color"]};font-weight:800;font-size:21px">{result["verdict_label"]}</span>'
           f'</div>')
        md(f'<div class="pp-chart-note" style="margin-top:6px">{result["verdict_label"]}: '
           f'{cap_text}</div>')
        md(gauge_html)
        md(f'<div class="pp-chart-note" style="margin-top:6px">{cap_text}</div>')
        # Caption for the coverage gauge.
        gauge_caption = budget_caption(result, period, area, hsize)
        md(f'<div class="pp-interp"><b>What this shows:</b> {esc(gauge_caption)}</div>')

    # ── KPI cards ─────────────────────────────────────────────────
    k1, k2, k3 = st.columns(3)
    with k1:
        shell.kpi_card("Estimated monthly cost", theme.format_value("cpi", result["monthly_avg"]), "₱",
                       tone="green", foot=f"for a {hsize}-person household", flat=True)
    with k2:
        gap_tone = "green" if result["gap"] >= 0 else "red"
        shell.kpi_card("Budget gap", theme.format_value("cpi", abs(result["gap"])), "₱",
                       tone=gap_tone,
                       delta=("surplus" if result["gap"] >= 0 else "shortfall"),
                       bad=result["gap"] < 0, flat=True,
                       foot="for the whole period")
    with k3:
        shell.kpi_card("Budget runway", f"{result['runway']:.1f}", "months",
                       tone="green", foot=f"at estimated monthly cost", flat=True)

    # ── Funded vs unfunded by month ─────────────────────────────────
    remaining = result["budget_total"]
    months_labels = []
    funded = []
    unfunded = []
    d = pd.Timestamp(result["latest_month"])
    for m in range(period):
        months_labels.append((d + pd.DateOffset(months=m)).strftime("%b %Y"))
        cost = result["monthly_costs"][m]
        f = min(remaining, cost)
        u = cost - f
        funded.append(f)
        unfunded.append(u)
        remaining -= f

    ran_out_idx = None
    cum = 0.0
    for m in range(period):
        cum += result["monthly_costs"][m]
        if cum > result["budget_total"]:
            ran_out_idx = m
            break

    with section_card("Funded vs unfunded by month",
                      "How much of each month's cost your budget can cover", icon="trend"):
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=months_labels, y=funded, name="Covered by budget",
            marker_color="#1F6B4A", hovertemplate="%{x}<br>Covered: ₱%{y:.0f}<extra></extra>",
        ))
        fig.add_trace(go.Bar(
            x=months_labels, y=unfunded, name="Shortfall",
            marker_color="#E4572E", hovertemplate="%{x}<br>Shortfall: ₱%{y:.0f}<extra></extra>",
        ))
        themed_figure(fig, height=300)
        fig.update_layout(barmode="stack", showlegend=True,
                          legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                                      font=dict(size=11)))
        fig.update_yaxes(title="Pesos", tickprefix="₱", gridcolor="#eef4ef", zeroline=False)
        fig.update_xaxes(title=None, showgrid=False)
        st.plotly_chart(fig, config={"displayModeBar": False})
        if ran_out_idx is not None:
            md(f'<div class="pp-chart-note">Your budget runs out in {months_labels[ran_out_idx]}.</div>')
        # Caption built from the real result numbers.
        budget_cap = budget_caption(result, period, area, hsize)
        md(f'<div class="pp-interp"><b>What this shows:</b> {esc(budget_cap)}</div>')

    # ── How estimated ─────────────────────────────────────────────
    src_region = result["cpi_region"]
    src_note = (f"FIES 2023 average household spending "
                f"{'(national figure used for ' + area_label(area) + ')' if result['used_national_fies'] else ''}; "
                f"CPI adjustment from {sources.FIES_YEAR} to {month_label(result['latest_month'])} "
                f"using {src_region} CPI; household size {hsize} vs average {AVG_HOUSEHOLD_SIZE}; "
                f"months 2–3 grown by the CPI forecast.")
    md(f'<div class="pp-chart-note"><b>How this was estimated:</b> {src_note}</div>')
    md('<div class="pp-chart-note">This is an estimate based on average households, not a guarantee of '
       'your actual costs.</div>')


render()
