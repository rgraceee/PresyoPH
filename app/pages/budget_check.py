"""Screen: Budget Check — decision support for household cost coverage.

UI-only restyle. All calculation logic, verdict rules, and backend functions
are unchanged; only presentation is modified.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.ui import charts, queries
from app.ui.components import ICONS, md, section_card, esc
from app.ui.layout import month_label, month_options, area_options, area_label
from backend import data, sources

PERIOD_OPTS = [1, 2, 3]
BUDGET_TYPE_OPTS = ["Per month", "Full period"]
AVG_HOUSEHOLD_SIZE = 4

_ACCENT = "#1F6B4A"
_MUTED = "#6B7A72"
_AMBER = "#F0A92E"
_RED = "#E4572E"
_BLUE = "#0891B2"
_LIGHT_GREEN = "#6f9f68"
_FOREST = "#0b3d2e"
_FOREST2 = "#14532d"
_CREAM = "#fdf6e7"
_WARM_BORDER = "#e7d3a8"


def _init_state():
    defaults = {
        "bc_region": data.NATIONAL,
        "bc_budget": 0.0,
        "bc_budget_type": BUDGET_TYPE_OPTS[1],
        "bc_period": 1,
        "bc_household_size": AVG_HOUSEHOLD_SIZE,
        "bc_extra_pct": 0.0,
        "bc_show_breakdown": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _reset():
    st.session_state["bc_region"] = data.NATIONAL
    st.session_state["bc_budget"] = 0.0
    st.session_state["bc_budget_type"] = BUDGET_TYPE_OPTS[1]
    st.session_state["bc_period"] = 1
    st.session_state["bc_household_size"] = AVG_HOUSEHOLD_SIZE
    st.session_state["bc_extra_pct"] = 0.0
    st.session_state["bc_show_breakdown"] = False
    st.rerun()


def _safe_index(options, value, fallback=0):
    try:
        return options.index(value)
    except (ValueError, TypeError):
        return fallback


def _money(v):
    return f"₱{float(v):,.0f}"


def _field_label(text):
    return f'<div class="bc-field-label">{esc(text)}</div>'


def _field_help(text):
    return f'<div class="bc-field-help">{esc(text)}</div>'


def _segmented_css(key):
    """Gray track; selected option = raised white pill with darker text."""
    return (
        '<style>'
        f'[data-testid="stSegmentedControl"][data-key="{key}"] > div {{'
        f'background:#f2f5f4;border:1px solid #D9E2DC;border-radius:999px;padding:2px;'
        f'}}'
        f'[data-testid="stSegmentedControl"][data-key="{key}"] button {{'
        f'background:transparent !important;border:0 !important;color:{_MUTED} !important;'
        f'border-radius:999px !important;padding:6px 14px !important;font-weight:700 !important;'
        f'}}'
        f'[data-testid="stSegmentedControl"][data-key="{key}"] button[aria-checked="true"] {{'
        f'background:#fff !important;color:{_ACCENT} !important;'
        f'box-shadow:0 2px 6px rgba(20,38,29,0.10) !important;'
        f'}}'
        f'</style>'
    )
    """Gray track; selected option = raised white pill with darker text."""
    return (
        '<style>'
        f'[data-testid="stSegmentedControl"][data-key="{key}"] > div {{'
        f'background:#f2f5f4;border:1px solid #D9E2DC;border-radius:999px;padding:2px;'
        f'}}'
        f'[data-testid="stSegmentedControl"][data-key="{key}"] button {{'
        f'background:transparent !important;border:0 !important;color:{_MUTED} !important;'
        f'border-radius:999px !important;padding:6px 14px !important;font-weight:700 !important;'
        f'}}'
        f'[data-testid="stSegmentedControl"][data-key="{key}"] button[aria-checked="true"] {{'
        f'background:#fff !important;color:{_ACCENT} !important;'
        f'box-shadow:0 2px 6px rgba(20,38,29,0.10) !important;'
        f'}}'
        f'</style>'
    )


def _inject_css():
    md(
        '<style>'
        '.bc-eyebrow { font-size: 10px; font-weight: 800; color: var(--muted);'
        'text-transform: uppercase; letter-spacing: 0.12em; }'
        '.bc-title { font-size: 30px; font-weight: 800; color: var(--ink); margin: 0.15rem 0 0.25rem; line-height: 1.2; }'
        '.bc-sub { font-size: 14px; color: var(--muted); margin: 0 0 1rem; line-height: 1.5; }'
        '.bc-pill { display:inline-flex;align-items:center;gap:6px;font-size:11px;color:var(--muted);'
        'padding:3px 10px;border-radius:999px;border:1px solid #E8EEE9;background:#fff; }'
        '.bc-dot { width:7px;height:7px;border-radius:50%;background:var(--accent);display:inline-block; }'
        '.bc-reset { background:transparent !important;border:0 !important;color:var(--accent) !important;'
        'font-size:12px !important;font-weight:700 !important;text-decoration:underline !important;'
        'padding:0 !important;min-height:auto !important;box-shadow:none !important; }'
        '.bc-reset:hover { color:#14532d !important; }'
        '.bc-field-label { font-size: 10px; font-weight: 800; color: var(--muted);'
        'text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 4px; }'
        '.bc-field-help { font-size: 10.5px; color: var(--muted); margin-top: 2px; line-height: 1.35; }'
        '.bc-verdict { border-radius: 20px; padding: 1.25rem 1.25rem 1rem; color: #fff; }'
        '.bc-verdict-head { display:flex;align-items:center;gap:10px;margin-bottom:0.35rem; }'
        '.bc-verdict-pill { display:inline-flex;align-items:center;gap:6px;padding:5px 14px;'
        'border-radius:999px;font-size:13px;font-weight:800; }'
        '.bc-pill-short { background:#fdeae6;color:#E4572E; }'
        '.bc-pill-tight { background:#fdf3e3;color:#b46a00; }'
        '.bc-pill-comf { background:#E6F2EA;color:#14532d; }'
        '.bc-readiness { font-size:11px;font-weight:800;color:rgba(255,255,255,0.85);'
        'text-transform:uppercase;letter-spacing:0.08em;margin-top:0.1rem; }'
        '.bc-coverage { font-size:46px;font-weight:800;line-height:1.05;margin:0.2rem 0 0.05rem; }'
        '.bc-coverage small { font-size:18px;font-weight:700;opacity:0.9; }'
        '.bc-bar { height:8px;border-radius:999px;background:rgba(255,255,255,0.25);'
        'overflow:hidden;margin-top:0.55rem; }'
        '.bc-bar-fill { height:100%;border-radius:999px; }'
        '.bc-sentence { font-size:13.5px;line-height:1.55;margin-top:0.7rem;opacity:0.95; }'
        '.bc-donut { position:relative;width:86px;height:86px;border-radius:50%;margin-left:auto; }'
        '.bc-donut svg { display:block;width:100%;height:100%; }'
        '.bc-donut-center { position:absolute;inset:0;display:flex;flex-direction:column;'
        'align-items:center;justify-content:center; }'
        '.bc-donut-peso { font-size:14px;font-weight:800;line-height:1; }'
        '.bc-donut-label { font-size:9.5px;color:rgba(255,255,255,0.8);margin-top:2px; }'
        '.bc-stat { border:1px solid #E8EEE9;border-radius:16px;padding:0.85rem 1rem;'
        'background:#fff;margin-bottom:0.75rem; }'
        '.bc-stat:last-child { margin-bottom:0; }'
        '.bc-stat-tile { width:34px;height:34px;border-radius:10px;display:grid;place-items:center;'
        'font-size:16px;flex:none; }'
        '.bc-stat-body { display:flex;align-items:center;gap:10px; }'
        '.bc-stat-label { font-size:10.5px;font-weight:800;color:var(--muted);'
        'text-transform:uppercase;letter-spacing:0.06em; }'
        '.bc-stat-value { font-size:21px;font-weight:800;color:var(--ink);line-height:1.1; }'
        '.bc-stat-cap { font-size:11px;color:var(--muted);margin-top:3px;line-height:1.3; }'
        '.bc-notes { font-size:11px;color:var(--muted);line-height:1.55;'
        'margin-top:1rem;border-top:1px solid #f0f3f1;padding-top:0.75rem; }'
        '.bc-notes b { color:var(--ink); }'
        '.bc-empty { text-align:center;padding:2.5rem 1rem;color:var(--muted); }'
        '.bc-empty b { color:var(--ink);font-size:15px; }'
        '.bc-empty .pp-ico { width:34px;height:34px;border-radius:10px;background:#E6F2EA;'
        'color:var(--accent);display:grid;place-items:center;margin:0 auto 0.5rem; }'
        '.bc-meanings { background:#fdf6e7;border:1px solid #e7d3a8;border-radius:16px;'
        'padding:1rem 1.1rem; }'
        '.bc-meanings .bc-head { display:flex;align-items:flex-start;gap:10px; }'
        '.bc-meanings .bc-icon { width:34px;height:34px;border-radius:50%;background:#fde9d2;'
        'color:#b46a00;display:grid;place-items:center;font-size:16px;flex:none; }'
        '.bc-meanings .bc-tag { font-size:10px;font-weight:800;color:#b46a00;'
        'text-transform:uppercase;letter-spacing:0.12em;margin-bottom:2px;display:block; }'
        '.bc-meanings .bc-headline { font-size:16px;font-weight:800;color:var(--ink);margin:0 0 0.35rem;line-height:1.35; }'
        '.bc-meanings .bc-body { font-size:13px;color:var(--muted);line-height:1.6;margin:0; }'
        '.bc-footer { display:flex;justify-content:space-between;align-items:center;'
        'font-size:11px;color:var(--muted);margin-top:1.5rem;padding-top:0.75rem;border-top:1px solid #f0f3f1; }'
        '</style>'
    )


def render():
    months = month_options("cpi")
    latest_month = months[-1]

    _init_state()
    _inject_css()
    if st.session_state["bc_region"] not in area_options():
        st.session_state["bc_region"] = data.NATIONAL
    if st.session_state["bc_period"] not in PERIOD_OPTS:
        st.session_state["bc_period"] = 1
    if st.session_state["bc_budget_type"] not in BUDGET_TYPE_OPTS:
        st.session_state["bc_budget_type"] = BUDGET_TYPE_OPTS[1]
    if not isinstance(st.session_state["bc_household_size"], (int, float)) \
            or st.session_state["bc_household_size"] < 1 or st.session_state["bc_household_size"] > 8:
        st.session_state["bc_household_size"] = AVG_HOUSEHOLD_SIZE
    if not isinstance(st.session_state["bc_extra_pct"], (int, float)) \
            or st.session_state["bc_extra_pct"] < 0:
        st.session_state["bc_extra_pct"] = 0.0

    area = st.session_state["bc_region"]
    budget = float(st.session_state["bc_budget"])
    btype = st.session_state["bc_budget_type"]
    period = int(st.session_state["bc_period"])
    hsize = int(st.session_state["bc_household_size"])
    buffer_pct = float(st.session_state["bc_extra_pct"])
    period_word = "month" if period == 1 else "months"

    # ── A. Header ─────────────────────────────────────────────────────
    md(_segmented_css("bc_period"))
    md(_segmented_css("bc_budget_type"))
    md(
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:1rem;margin-bottom:0.25rem">'
        f'<div style="display:flex;align-items:center;gap:8px">'
        f'<span style="width:10px;height:10px;border-radius:50%;background:var(--accent);display:inline-block;"></span>'
        f'<span class="bc-eyebrow">HOUSEHOLD INTELLIGENCE</span>'
        f'</div>'
        f'<span class="bc-pill"><span class="bc-dot"></span>Updated {month_label(latest_month)}</span>'
        f'</div>'
        f'<div class="bc-title">Can your budget keep up?</div>'
        f'<div class="bc-sub">Compare your plan against current household costs and see exactly how far it goes.</div>'
    )

    # ── Empty state ───────────────────────────────────────────────────
    if budget <= 0:
        md(_segmented_css("bc_period"))
        md(_segmented_css("bc_budget_type"))
        with section_card("Set your assumptions", "Adjust the details to match your household plan.",
                          right='<button class="bc-reset">Reset values</button>', icon="wallet"):
            c1, c2, c3 = st.columns([2.2, 1.6, 1.6], vertical_alignment="bottom")
            with c1:
                md(_field_label("Region"))
                st.selectbox("Region", area_options(), format_func=area_label,
                             index=_safe_index(area_options(), st.session_state["bc_region"]),
                             key="bc_region", label_visibility="collapsed")
            with c2:
                md(_field_label("Household size"))
                st.number_input("Household size", min_value=1, max_value=8, step=1,
                                value=int(st.session_state["bc_household_size"]),
                                key="bc_household_size", label_visibility="collapsed")
                md(_field_help("Includes adults and children"))
            with c3:
                md(_field_label("Plan duration"))
                st.segmented_control("Months", PERIOD_OPTS,
                                     default=st.session_state["bc_period"],
                                     key="bc_period", label_visibility="collapsed")
            c4, c5, c6 = st.columns([2.2, 1.8, 1.8], vertical_alignment="bottom")
            with c4:
                md(_field_label("Your budget (₱)"))
                st.number_input("Budget", min_value=0.0, step=0.0, format="%.0f",
                                value=float(st.session_state["bc_budget"]),
                                key="bc_budget", label_visibility="collapsed")
            with c5:
                md(_field_label("Budget is for"))
                st.segmented_control("Type", BUDGET_TYPE_OPTS,
                                     default=st.session_state["bc_budget_type"],
                                     key="bc_budget_type", label_visibility="collapsed")
            with c6:
                md(_field_label("Price increase buffer (%)"))
                st.number_input("Buffer", min_value=0.0, step=1.0, format="%.0f",
                                value=float(st.session_state["bc_extra_pct"]),
                                key="bc_extra_pct", label_visibility="collapsed")
        md(
            '<div class="bc-empty">'
            f'{ICONS["wallet"]}'
            '<b>Enter a budget greater than zero</b> to see whether it covers your expected costs.'
            '</div>'
        )
        md('<div class="bc-footer"><div>PresyoPH uses PSA household spending and CPI forecast data.</div>'
           '<div>Forecasts are estimates, not financial advice.</div></div>')
        return

    md(_segmented_css("bc_period"))
    md(_segmented_css("bc_budget_type"))

    # ── Assumptions card ──────────────────────────────────────────────
    with section_card("Set your assumptions", "Adjust the details to match your household plan.",
                      right='<button class="bc-reset">Reset values</button>', icon="wallet"):
        c1, c2, c3 = st.columns([2.2, 1.6, 1.6], vertical_alignment="bottom")
        with c1:
            md(_field_label("Region"))
            st.selectbox("Region", area_options(), format_func=area_label,
                         index=_safe_index(area_options(), st.session_state["bc_region"]),
                         key="bc_region", label_visibility="collapsed")
        with c2:
            md(_field_label("Household size"))
            st.number_input("Household size", min_value=1, max_value=8, step=1,
                            value=int(st.session_state["bc_household_size"]),
                            key="bc_household_size", label_visibility="collapsed")
            md(_field_help("Includes adults and children"))
        with c3:
            md(_field_label("Plan duration"))
            st.segmented_control("Months", PERIOD_OPTS,
                                 default=st.session_state["bc_period"],
                                 key="bc_period", label_visibility="collapsed")
        c4, c5, c6 = st.columns([2.2, 1.8, 1.8], vertical_alignment="bottom")
        with c4:
            md(_field_label("Your budget (₱)"))
            st.number_input("Budget", min_value=0.0, step=0.0, format="%.0f",
                            value=float(st.session_state["bc_budget"]),
                            key="bc_budget", label_visibility="collapsed")
        with c5:
            md(_field_label("Budget is for"))
            st.segmented_control("Type", BUDGET_TYPE_OPTS,
                                 default=st.session_state["bc_budget_type"],
                                 key="bc_budget_type", label_visibility="collapsed")
        with c6:
            md(_field_label("Price increase buffer (%)"))
            st.number_input("Buffer", min_value=0.0, step=1.0, format="%.0f",
                            value=float(st.session_state["bc_extra_pct"]),
                            key="bc_extra_pct", label_visibility="collapsed")

    # ── Calculations (backend logic unchanged) ────────────────────────
    base = data.estimate_budget(area, budget, btype, period, hsize, extra_pct=0.0)
    if "error" in base:
        md(f'<div class="bc-empty"><b>{esc(base["error"])}</b></div>')
        md('<div class="bc-footer"><div>PresyoPH uses PSA household spending and CPI forecast data.</div>'
           '<div>Forecasts are estimates, not financial advice.</div></div>')
        return

    buf_result = None
    if buffer_pct > 0:
        buf_result = data.estimate_budget(area, budget, btype, period, hsize, extra_pct=buffer_pct)

    verdict_label = base["verdict_label"]
    verdict_color = base["verdict_color"]
    budget_total = base["budget_total"]
    estimated_total = base["estimated_total"]
    estimated_total_upper = base["estimated_total_upper"]
    min_comfortable = base["min_comfortable_total"]
    first_short = base["first_short_month"]
    monthly_avg = base["monthly_avg"]
    gap = base["gap"]
    runway = base["runway"]

    share = budget_total / estimated_total * 100 if estimated_total else 0
    gap_abs = abs(gap)
    need_comf = min_comfortable - budget_total
    left_over = budget_total - estimated_total

    pill_cls = {"Comfortable": "bc-pill-comf", "Tight": "bc-pill-tight", "Short": "bc-pill-short"}[verdict_label]
    pill_text = {"Comfortable": "Comfortable", "Tight": "Tight",
                 "Short": f"Short by {_money(gap_abs)}"}[verdict_label]
    bar_color = {"Comfortable": _LIGHT_GREEN, "Tight": _AMBER, "Short": _RED}[verdict_label]
    coverage_bar = min(share / 100.0, 1.0)

    if verdict_label == "Short":
        bottom = (f"Your budget covers {share:.0f}% of the expected {period_word} cost. "
                  f"Add {_money(gap_abs)} to fully fund this plan.")
    elif verdict_label == "Tight":
        bottom = (f"Your budget covers {share:.0f}% of the expected {period_word} cost. "
                  f"Add {_money(need_comf)} to be Comfortable.")
    else:
        bottom = (f"Your budget covers {share:.0f}% of the expected {period_word} cost. "
                  f"You have {_money(left_over)} to spare.")

    buffer_line = ""
    if buf_result is not None:
        bshare = budget_total / buf_result["estimated_total"] * 100 if buf_result["estimated_total"] else 0
        buffer_line = (f"With a {buffer_pct:.0f}% price buffer: "
                       f"{buf_result['verdict_label']}. Estimated cost {_money(buf_result['estimated_total'])}; "
                       f"{_money(buf_result['min_comfortable_total'])} to be Comfortable.")

    # ── C. Results row ────────────────────────────────────────────────
    left, right = st.columns([3, 2], vertical_alignment="top")

    with left:
        md(f'<div class="bc-verdict" style="background:linear-gradient(135deg,{_FOREST} 0%,{_FOREST2} 100%)">'
           f'<div class="bc-verdict-head">'
           f'<span class="bc-verdict-pill {pill_cls}">{esc(pill_text)}</span>'
           f'<div style="margin-left:auto"><span class="bc-donut">'
           f'<svg viewBox="0 0 34 34">'
           f'<circle cx="17" cy="17" r="14" fill="none" stroke="rgba(255,255,255,0.2)" stroke-width="8"/>'
           f'<circle cx="17" cy="17" r="14" fill="none" stroke="{bar_color}" stroke-width="8" '
           f'stroke-dasharray="{coverage_bar * 88:.2f} 88" stroke-linecap="round" transform="rotate(-90 17 17)"/>'
           f'</svg>'
           f'<div class="bc-donut-center"><div class="bc-donut-peso">₱</div>'
           f'<div class="bc-donut-label">coverage</div></div>'
           f'</span></div>'
           f'</div>'
           f'<div class="bc-readiness">Budget readiness</div>'
           f'<div class="bc-coverage">{share:.0f}<small>%</small></div>'
           f'<div class="bc-bar"><div class="bc-bar-fill" style="width:{coverage_bar*100:.0f}%;background:{bar_color}"></div></div>'
           f'<div class="bc-sentence">{esc(bottom)}</div>'
           f'{f"<div class=\"bc-sentence\" style=\"opacity:0.9\">{esc(buffer_line)}</div>" if buffer_line else ""}'
           f'</div>')

    with right:
        gap_tone = _ACCENT if gap >= 0 else _RED
        gap_label_val = "fully funded" if gap >= 0 else _money(gap_abs)
        gap_val_color = _ACCENT if gap >= 0 else _RED
        s1, s2, s3 = st.container(), st.container(), st.container()
        with s1:
            md(f'<div class="bc-stat">'
               f'<div class="bc-stat-body">'
               f'<span class="bc-stat-tile" style="background:#E6F2EA;color:#14532d">{ICONS["wallet"]}</span>'
               f'<div><div class="bc-stat-label">Monthly cost</div>'
               f'<div class="bc-stat-value">{_money(monthly_avg)}</div>'
               f'<div class="bc-stat-cap">for {hsize} person' + ('' if hsize == 1 else 's') + '</div>'
               f'</div></div></div>')
        with s2:
            md(f'<div class="bc-stat">'
               f'<div class="bc-stat-body">'
               f'<span class="bc-stat-tile" style="background:#fde9d2;color:#b46a00">{ICONS["trend"]}</span>'
               f'<div><div class="bc-stat-label">Budget gap</div>'
               f'<div class="bc-stat-value" style="color:{gap_val_color}">{_money(gap_abs)}</div>'
               f'<div class="bc-stat-cap">{gap_label_val} for the full period</div>'
               f'</div></div></div>')
        with s3:
            md(f'<div class="bc-stat">'
               f'<div class="bc-stat-body">'
               f'<span class="bc-stat-tile" style="background:#eef4fb;color:#0891b2">{ICONS["calendar"]}</span>'
               f'<div><div class="bc-stat-label">Budget runway</div>'
               f'<div class="bc-stat-value">{runway:.1f} months</div>'
               f'<div class="bc-stat-cap">at expected spending</div>'
               f'</div></div></div>')

    # ── D. Funded vs unfunded ─────────────────────────────────────────
    remaining = budget_total
    months_labels = []
    funded = []
    unfunded = []
    d = pd.Timestamp(base["latest_month"])
    for m in range(period):
        months_labels.append("Month 1" if period == 1 else f"Month {m + 1}")
        cost = base["monthly_costs"][m]
        f = min(remaining, cost)
        u = cost - f
        funded.append(f)
        unfunded.append(u)
        remaining -= f

    with section_card("Funded vs. unfunded",
                      "See how your budget is allocated across the plan.",
                      right=f'<span style="display:flex;gap:10px;align-items:center">'
                      f'<span style="display:inline-flex;align-items:center;gap:4px;font-size:10px">'
                      f'<span style="width:8px;height:8px;border-radius:2px;background:{_ACCENT};display:inline-block;"></span>'
                      f'<span>Funded</span></span>'
                      f'<span style="display:inline-flex;align-items:center;gap:4px;font-size:10px">'
                      f'<span style="width:8px;height:8px;border-radius:2px;background:{_RED};display:inline-block;"></span>'
                      f'<span>Shortfall</span></span>'
                      f'</span>', icon="trend"):
        mid = estimated_total / 2
        cA, cB = st.columns(2)
        with cA:
            md(f'<div style="font-size:11px;font-weight:800;color:var(--ink)">Available budget</div>'
               f'<div style="font-size:13px;font-weight:800;color:var(--accent)">{_money(budget_total)}</div>')
        with cB:
            md(f'<div style="font-size:11px;font-weight:800;color:var(--ink)">Expected cost</div>'
               f'<div style="font-size:13px;font-weight:800;color:var(--muted)">{_money(estimated_total)}</div>')

        fig = charts.ranked_bar_figure(
            months_labels, funded,
            reference=estimated_total,
            reference_label="Expected cost",
            color=_ACCENT,
            suffix="",
            height=180 + 40 * (period - 1),
        )
        # Add shortfall as an overlay bar on top of funded segments.
        shortfall_only = [max(u, 0.0) for u in unfunded]
        fig.add_trace(go.Bar(
            y=months_labels, x=shortfall_only, name="Shortfall",
            orientation="h", marker_color=_RED,
            text=[_money(u) if u > estimated_total * 0.06 else "" for u in unfunded],
            textposition="outside", textfont=dict(size=10, color="#b46a00"),
            hovertemplate="%{y}<br>Shortfall: ₱%{x:.0f}<extra></extra>",
        ))
        fig.update_layout(
            barmode="stack", showlegend=False,
            margin=dict(l=56, r=8, t=28, b=34),
        )
        fig.update_xaxes(
            title="Pesos (₱)", title_font=dict(size=11, color="#6B7A72"),
            showgrid=True, gridcolor="#eef4ef", zeroline=False,
            range=[0, estimated_total * 1.12],
            tickvals=[0, mid, estimated_total],
            ticktext=[f"₱{0:,.0f}", f"₱{mid:,.0f}", f"₱{estimated_total:,.0f}"],
            tickfont=dict(size=10.5, color="#6B7A72"),
        )
        fig.update_yaxes(
            title="Month", title_font=dict(size=11, color="#6B7A72"),
            showgrid=False, zeroline=False, tickfont=dict(size=11, color="#14261D"),
            automargin=True,
        )
        st.plotly_chart(fig, config={"displayModeBar": False}, use_container_width=True)

        fully_covered = period if first_short is None else first_short - 1
        if first_short is not None:
            month_name = "Month 1" if period == 1 else f"Month {first_short}"
            md(f'<div style="border-left:4px solid {_AMBER};background:#fdf3e3;border-radius:0 10px 10px 0;'
               f'padding:0.65rem 0.9rem;margin-top:0.75rem">'
               f'<div style="font-size:13px;font-weight:800;color:#b46a00">Your budget runs out in {month_name}.</div>'
               f'<div style="font-size:11.5px;color:var(--muted);margin-top:2px">Only {fully_covered} of {period} '
               f'{period_word} are fully covered.</div>'
               f'</div>')
        else:
            md(f'<div style="border-left:4px solid {_ACCENT};background:#E6F2EA;border-radius:0 10px 10px 0;'
               f'padding:0.65rem 0.9rem;margin-top:0.75rem">'
               f'<div style="font-size:13px;font-weight:800;color:#14532d">Your budget covers all {period} '
               f'{period_word}.</div>'
               f'<div style="font-size:11.5px;color:var(--muted);margin-top:2px">Every month is fully funded.</div>'
               f'</div>')

    # ── E. What this means ────────────────────────────────────────────
    share_ratio = budget_total / estimated_total if estimated_total else 0
    if verdict_label == "Comfortable":
        headline = "Your budget has room to spare"
        sent1 = f"You have {_money(left_over)} to spare."
    elif verdict_label == "Tight":
        headline = "Your budget covers the expected cost, with little margin"
        sent1 = f"Add about {_money(need_comf)} more to be Comfortable."
    else:
        headline = ("A small adjustment closes the gap" if share_ratio >= 0.85
                    else "There is a significant gap to close")
        per_month = gap_abs / period if period else 0
        sent1 = f"Set aside about {_money(per_month)} more per month to close the gap."

    try:
        cat_ranking = data.get_category_comparison("cpi", date=latest_month, area=area)
        top_cats = cat_ranking.head(3) if not cat_ranking.empty else None
    except Exception:
        top_cats = None
    try:
        changes = queries.get_category_changes(1, date=latest_month, area=area)
        fastest = changes.iloc[0] if not changes.empty else None
    except Exception:
        fastest = None

    sent2 = ""
    if top_cats is not None and len(top_cats) > 0:
        names = [r.label for r in top_cats.itertuples()]
        sent2 = "Projected spending is led by " + ", ".join(names[:3]) + "."

    has_breakdown = top_cats is not None or fastest is not None

    with st.container():
        md('<div class="bc-meanings">')
        cL, cR = st.columns([5, 1], vertical_alignment="center")
        with cL:
            md(f'<div class="bc-head">{ICONS["bulb"]}'
               f'<div><span class="bc-tag">WHAT THIS MEANS</span>'
               f'<div class="bc-headline">{esc(headline)}</div>'
               f'<p class="bc-body">{esc(sent1)} ' + (esc(sent2) if sent2 else "") + '</p></div></div>')
        with cR:
            if st.button("View cost breakdown →", key="bc_view_bd"):
                st.session_state["bc_show_breakdown"] = not st.session_state.get("bc_show_breakdown", False)
                st.rerun()
        md('</div>')

        if st.session_state.get("bc_show_breakdown", False) and has_breakdown:
            with section_card("Cost breakdown", "Details behind the numbers.", icon="file"):
                if top_cats is not None and len(top_cats) > 0:
                    labels = [r.label for r in top_cats.itertuples()]
                    values = [float(r.value) for r in top_cats.itertuples()]
                    st.plotly_chart(
                        charts.ranked_bar_figure(labels, values, height=220),
                        config={"displayModeBar": False}, use_container_width=True)
                if fastest is not None:
                    md(f'<div class="bc-notes"><b>Fastest-rising category:</b> '
                       f'{esc(fastest.label)} ({fastest.change_pct:+.1f}% last month).</div>')
                if buffer_pct > 0 and buf_result is not None:
                    md(f'<div class="bc-notes"><b>Buffer effect:</b> at {buffer_pct:.0f}% the verdict becomes '
                       f'{buf_result["verdict_label"]} with an estimated cost of {_money(buf_result["estimated_total"])}.</div>')
                try:
                    err = data.get_error_by_step("cpi", area=area)
                    step_cols = [c for c in err.columns if c != "model"]
                    step1 = err.iloc[0][step_cols].mean() if len(step_cols) else None
                    step3 = err.iloc[2][step_cols].mean() if len(step_cols) and len(err) >= 3 else None
                    step12 = err.iloc[-1][step_cols].mean() if len(step_cols) else None
                    rel_text = (f"Forecasts are more reliable for one to three months than for longer horizons. "
                                f"Average error: about {step1:.1f} index points one month ahead, "
                                f"{step3:.1f} at three months, rising to {step12:.1f} at twelve months.")
                except Exception:
                    rel_text = "Forecasts are more reliable for one to three months than for longer horizons."
                md(f'<div class="bc-notes"><b>Reliability:</b> {esc(rel_text)}</div>')
                src_region = base["cpi_region"]
                src_note = (f"FIES 2023 average household spending "
                            f"{'(national figure used for ' + area_label(area) + ')' if base['used_national_fies'] else ''}; "
                            f"CPI adjustment from {sources.FIES_YEAR} to {month_label(base['latest_month'])} "
                            f"using {src_region} CPI; household size {hsize} vs average {AVG_HOUSEHOLD_SIZE} "
                            f"(an assumption; FIES gives per-family, not per-person, costs); months 2–3 grown by "
                            f"the CPI forecast; extra price rise of {buffer_pct:.0f}% applied to all months.")
                md(f'<div class="bc-notes"><b>How this was estimated:</b> {esc(src_note)}</div>')

    # ── Footer ────────────────────────────────────────────────────────
    md('<div class="bc-footer"><div>PresyoPH uses PSA household spending and CPI forecast data.</div>'
       '<div>Forecasts are estimates, not financial advice.</div></div>')


render()
