"""Screen: Budget Check — decision support for household cost coverage.

All calculation logic lives in ``backend.data.budget_check`` (single source of
truth); this file only handles inputs and presentation.
"""

import plotly.graph_objects as go
import streamlit as st

from app.ui import queries, shell
from app.ui.components import ICONS, md, section_card, section_head, esc
from app.ui.layout import month_label, month_options, area_options, area_label
from backend import data, sources

PERIOD_OPTS = [1, 2, 3]
BUDGET_TYPE_OPTS = ["Per month", "Full period"]
AVG_HOUSEHOLD_SIZE = 1

_PERIOD_LABELS = {1: "1 month", 2: "2 months", 3: "3 months"}

# Split table column widths, shared by the header, essential rows and added rows
# so they line up. Added rows leave the last one ("Not applicable") empty.
_SPLIT_COLS = [3, 1.7, 1.4, 1.6, 1.3, 1.0]

_ESSENTIAL_CODES = list(data.ESSENTIALS)
_NON_ESSENTIAL_CODES = [c for c in data.EVERYTHING if c not in data.ESSENTIALS]
ALL_CATEGORY_CODES = _ESSENTIAL_CODES + _NON_ESSENTIAL_CODES

LEVEL_DISPLAY = {
    "ESSENTIALS": "Essentials",
    "EVERYTHING": "Everything",
}

LEVEL_CHIP = {
    "Below essentials": ("Below essentials", "bc-pill-below"),
    "ESSENTIALS": ("Essentials covered", "bc-pill-essentials"),
    "EVERYTHING": ("Everything covered", "bc-pill-everything"),
}

# widget keys
_K_REGION = "bc_region"
_K_BUDGET = "bc_budget"
_K_BTYPE = "bc_budget_type"
_K_PERIOD = "bc_period"
_K_HSIZE = "bc_household_size"
_K_EXTRA = "bc_extra_pct"
_K_SPLIT = "bc_split"
_K_ADDED = "bc_added_categories"


def _alloc_key(code):
    return f"bc_alloc_{code}"


def _na_key(code):
    return f"bc_na_{code}"


def _cat_label(code):
    return code.split(" - ", 1)[-1]


def _money(v):
    return "₱{:,.0f}".format(float(v))


def _field_label(text):
    return f'<div class="bc-field-label">{esc(text)}</div>'


def _field_help(text):
    return f'<div class="bc-field-help">{esc(text)}</div>'


def _short_label(item):
    return item.split(" - ", 1)[-1]


def _estimate_tag():
    return '<span class="bc-estimate" title="Estimated from average family spending and assumed category shares. Not official category data.">Estimate</span>'


def _on_allocation_change():
    """Auto-raise the whole budget when allocations exceed it."""
    total = 0.0
    for code in ALL_CATEGORY_CODES:
        if st.session_state.get(_na_key(code), False):
            continue
        total += float(st.session_state.get(_alloc_key(code), 0.0) or 0.0)
    budget = float(st.session_state.get(_K_BUDGET, 0) or 0)
    if total > budget:
        st.session_state[_K_BUDGET] = total


def _init_state():
    defaults = {
        _K_REGION: data.NATIONAL,
        _K_BUDGET: 0.0,
        _K_BTYPE: BUDGET_TYPE_OPTS[0],
        _K_PERIOD: 1,
        _K_HSIZE: AVG_HOUSEHOLD_SIZE,
        _K_EXTRA: 0.0,
        _K_SPLIT: False,
        _K_ADDED: [],
        "bc_step1_open": True,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
    # Streamlit drops a widget's value once the widget is not drawn, so collapsing
    # Step 1 would reset the budget to 0. Re-assigning each value keeps it.
    for k in (_K_REGION, _K_BUDGET, _K_BTYPE, _K_PERIOD, _K_HSIZE, _K_EXTRA):
        st.session_state[k] = st.session_state[k]
    for code in ALL_CATEGORY_CODES:
        st.session_state.setdefault(_alloc_key(code), 0.0)
        st.session_state.setdefault(_na_key(code), False)


def _reset():
    st.session_state[_K_REGION] = data.NATIONAL
    st.session_state[_K_BUDGET] = 0.0
    st.session_state[_K_BTYPE] = BUDGET_TYPE_OPTS[0]
    st.session_state[_K_PERIOD] = 1
    st.session_state[_K_HSIZE] = AVG_HOUSEHOLD_SIZE
    st.session_state[_K_EXTRA] = 0.0
    st.session_state[_K_SPLIT] = False
    st.session_state[_K_ADDED] = []
    for code in ALL_CATEGORY_CODES:
        st.session_state[_alloc_key(code)] = 0.0
        st.session_state[_na_key(code)] = False
    st.session_state["bc_step1_open"] = True
    st.rerun()


def get_inputs():
    """Read all inputs from session state (single source of truth)."""
    return {
        _K_REGION: st.session_state.get(_K_REGION),
        _K_BUDGET: float(st.session_state.get(_K_BUDGET, 0) or 0),
        _K_BTYPE: st.session_state.get(_K_BTYPE, BUDGET_TYPE_OPTS[0]),
        _K_PERIOD: int(st.session_state.get(_K_PERIOD, 1)),
        _K_HSIZE: int(st.session_state.get(_K_HSIZE, AVG_HOUSEHOLD_SIZE)),
        _K_EXTRA: float(st.session_state.get(_K_EXTRA, 0) or 0),
        _K_SPLIT: bool(st.session_state.get(_K_SPLIT, False)),
        _K_ADDED: list(st.session_state.get(_K_ADDED, [])),
    }


def inputs_summary(inputs):
    """Pure one-line summary of the current inputs."""
    area = inputs[_K_REGION]
    area_lbl = "Philippines (national)" if area == data.NATIONAL else area
    return "{} - {} person - {} per {} - {}".format(
        area_lbl,
        inputs[_K_HSIZE],
        _money(inputs[_K_BUDGET]),
        "month" if inputs[_K_BTYPE] == "Per month" else "period",
        _PERIOD_LABELS.get(inputs[_K_PERIOD], str(inputs[_K_PERIOD])),
    )


def should_render_results(inputs):
    """Pure: True only when the budget is greater than zero."""
    return float(inputs.get(_K_BUDGET, 0) or 0) > 0


def get_allocations():
    """Build the allocations dict once from widget state.

    The same dict feeds the Step 2 row pills and data.budget_check, so results
    always match the pills (fixes A1).
    """
    inputs = get_inputs()
    split_on = inputs[_K_SPLIT]
    budget_val = inputs[_K_BUDGET]
    period = inputs[_K_PERIOD]

    allocations = {}
    not_applicable = []
    added_categories = list(inputs[_K_ADDED])
    allocated_total = 0.0

    if split_on:
        for code in ALL_CATEGORY_CODES:
            na = bool(st.session_state.get(_na_key(code), False))
            amt = float(st.session_state.get(_alloc_key(code), 0.0) or 0.0)
            if na:
                not_applicable.append(code)
                continue
            allocations[code] = amt
            allocated_total += amt

    budget_raised = False
    if split_on and allocated_total > budget_val:
        st.session_state[_K_BUDGET] = allocated_total
        budget_raised = True
        budget_val = allocated_total

    left_to_allocate = budget_val - allocated_total
    return allocations, not_applicable, added_categories, allocated_total, \
        left_to_allocate, budget_raised, budget_val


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
        '.bc-as-title { font-size: 20px; font-weight: 800; color: var(--ink); margin: 0 0 0.25rem; line-height: 1.25; }'
        '.bc-as-sub { font-size: 14px; color: var(--muted); margin: 0 0 1.25rem; line-height: 1.5; }'
        '.bc-group-label { font-size: 10px; font-weight: 800; letter-spacing: 0.14em;'
        'text-transform: uppercase; color: var(--muted); margin: 0 0 0.6rem;'
        'padding-bottom: 5px; border-bottom: 1px solid #f0f3f1; }'
        '.bc-field-label { font-size: 13px; font-weight: 500; color: var(--ink);'
        'margin: 0 0 5px; letter-spacing: -0.1px; }'
        '.bc-field-help { font-size: 12px; color: var(--muted); margin-top: 4px;'
        'line-height: 1.4; min-height: 1.2rem; }'
        '.bc-empty { text-align:center;padding:2.5rem 1rem;color:var(--muted); }'
        '.bc-empty b { color:var(--ink);font-size:15px; }'
        '.bc-hint { display:flex;align-items:flex-start;gap:0.55rem;font-size:14px;'
        'color:var(--muted);margin-top:0.85rem;line-height:1.5; }'
        '.bc-info-icon { width:16px;height:16px;border-radius:50%;border:1px solid var(--muted);'
        'color:var(--muted);font-size:11.5px;font-weight:800;display:grid;place-items:center;flex:none;margin-top:1px; }'
        '.bc-footer { display:flex;justify-content:space-between;align-items:center;'
        'font-size:11px;color:var(--muted);margin-top:1.5rem;padding-top:0.75rem;border-top:1px solid #f0f3f1; }'
        '.bc-raise { font-size:12.5px;color:#b46a00;margin:0.5rem 0;background:#fdf3e3;'
        'border:1px solid #f5dbb5;border-radius:10px;padding:0.6rem 0.8rem; }'
        '.bc-chip { font-size: 11px; font-weight: 800; color: var(--muted);'
        'text-transform: uppercase; letter-spacing: 0.12em; padding: 2px 10px;'
        'border: 1px solid #E5E7EB; border-radius: 999px; background: #fff; }'
        '.bc-status-ok { background: #E6F2EA; color: #14532d; border-color: #E6F2EA; }'
        '.bc-status-part { background: #fdf3e3; color: #b46a00; border-color: #fdf3e3; }'
        '.bc-status-bad { background: #fdeae6; color: #E4572E; border-color: #fdeae6; }'
        '.bc-status-na { background: #f2f5f4; color: #6B7A72; border-color: #eef4ef; }'
        '.bc-progress { width: 100%; height: 6px; border-radius: 999px;'
        'background: #eef4ef; overflow: hidden; }'
        '.bc-progress-fill { height: 100%; border-radius: 999px; background: var(--accent); }'
        '.bc-estimate { font-size: 10px; font-weight: 700; color: #6B7A72;'
        'border: 1px solid #d7dce0; border-radius: 4px; padding: 0 5px; margin-left: 4px;'
        'cursor: help; }'
        '.bc-banner { border-radius: 16px; padding: 0.9rem 1.1rem; margin: 1rem 0;'
        'border: 1px solid #E5E7EB; }'
        '.bc-banner.good { background: #f3f9f6; border-color: #E6F2EA; }'
        '.bc-banner.tight { background: #fdf3e3; border-color: #f5dbb5; }'
        '.bc-banner.short { background: #fdeae6; border-color: #fbc6c2; }'
        '.bc-banner-head { display: flex; align-items: baseline; gap: 0.5rem; }'
        '.bc-banner-headline { font-size: 16px; font-weight: 800; color: var(--ink); margin: 0; }'
        '.bc-banner-support { font-size: 12.5px; color: var(--muted); margin: 0.25rem 0 0; }'
        '.bc-tone-dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }'
        '.bc-tone-good { background: #1F6B4A; }'
        '.bc-tone-tight { background: #F0A92E; }'
        '.bc-tone-short { background: #E4572E; }'
        '.bc-tile-row { display: flex; gap: 10px; margin: 1rem 0; flex-wrap: wrap; }'
        '.bc-tile { flex: 1; min-width: 150px; border: 1px solid #E5E7EB;'
        'border-radius: 16px; padding: 0.9rem 1rem; background: #fff; }'
        '.bc-tile-label { font-size: 11px; font-weight: 800; color: var(--muted);'
        'text-transform: uppercase; letter-spacing: 0.12em; margin: 0 0 0.4rem; }'
        '.bc-tile-value { font-size: 20px; font-weight: 800; color: var(--ink); margin: 0 0 0.25rem; }'
        '.bc-tile-sub { font-size: 11.5px; color: var(--muted); margin: 0; }'
        '.bc-sentence { font-size: 13px; line-height: 1.55; color: var(--muted); margin: 0 0 8px; }'
        '.bc-suggestions { margin: 0 0 1rem; }'
        '.bc-caption { font-size: 11px; color: var(--muted); margin-top: 6px; }'
        '</style>'
    )


def render():
    months = month_options("cpi")
    latest_month = months[-1]

    _init_state()
    _inject_css()
    if st.session_state[_K_REGION] not in area_options():
        st.session_state[_K_REGION] = data.NATIONAL
    if st.session_state[_K_PERIOD] not in PERIOD_OPTS:
        st.session_state[_K_PERIOD] = 1
    if st.session_state[_K_BTYPE] not in BUDGET_TYPE_OPTS:
        st.session_state[_K_BTYPE] = BUDGET_TYPE_OPTS[0]

    inputs = get_inputs()
    (allocations, not_applicable, added_categories, allocated_total,
     left_to_allocate, budget_raised, budget_val) = get_allocations()

    area = inputs[_K_REGION]
    btype = inputs[_K_BTYPE]
    period = inputs[_K_PERIOD]
    hsize = inputs[_K_HSIZE]
    buffer_pct = inputs[_K_EXTRA]
    split_on = inputs[_K_SPLIT]

    # ── Header ────────────────────────────────────────────────────────────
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


    # ── Step 1 card: Household and budget ─────────────────────────────────
    if st.session_state.get("bc_step1_open", True):
        with section_card(key="section_bc_step1"):
            # Title and button share one row.
            hleft, hright = st.columns([5, 1], vertical_alignment="center")
            with hleft:
                section_head("Step 1: Household and budget", icon="house")
            with hright, st.container(horizontal_alignment="right"):
                if st.button("Done", key="bc_step1_done", help="Collapse this card", disabled=budget_val <= 0):
                    st.session_state["bc_step1_open"] = False
                    st.rerun()
            md('<div class="bc-as-sub">Estimates are based on average family spending.</div>')

            c1, c2 = st.columns([1, 1], gap="large")
            with c1:
                md('<div class="bc-group-label">HOUSEHOLD</div>')
                md(_field_label("Region"))
                st.selectbox("Region", area_options(), format_func=area_label,
                             key=_K_REGION, label_visibility="collapsed")
                md(_field_help(""))

                md(_field_label("Household size"))
                st.number_input("Household size", min_value=1, max_value=8, step=1,
                                key=_K_HSIZE, label_visibility="collapsed")
                md(_field_help("Includes adults and children"))

                md(_field_label("Plan duration"))
                st.segmented_control("Plan duration", PERIOD_OPTS,
                                     format_func=lambda p: _PERIOD_LABELS[p],
                                     key=_K_PERIOD, label_visibility="collapsed")
                md(_field_help(""))
            with c2:
                md('<div class="bc-group-label">BUDGET</div>')
                md(_field_label("Your budget (₱)"))
                st.number_input("Budget", min_value=0.0, step=0.0, format="%.0f",
                                key=_K_BUDGET, label_visibility="collapsed",
                                on_change=_on_allocation_change)
                if budget_raised:
                    md(f'<div class="bc-raise">Whole budget raised to {_money(budget_val)} to match your allocations.</div>')
                md(_field_help(""))

                md(_field_label("Budget is for"))
                st.segmented_control("Budget is for", BUDGET_TYPE_OPTS,
                                     key=_K_BTYPE, label_visibility="collapsed")
                md(_field_help(""))

                md(_field_label("Price increase buffer (%)"))
                st.number_input("Buffer", min_value=0.0, step=1.0, format="%.0f",
                                key=_K_EXTRA, label_visibility="collapsed",
                                on_change=_on_allocation_change)
                md(_field_help("Extra allowance for price increases"))
    else:
        with section_card(key="section_bc_step1"):
            hleft, hright = st.columns([5, 1], vertical_alignment="center")
            with hleft:
                section_head("Step 1: Household and budget", icon="house")
            with hright, st.container(horizontal_alignment="right"):
                if st.button("Edit", key="bc_step1_edit", help="Open this card"):
                    st.session_state["bc_step1_open"] = True
                    st.rerun()
            md(f'<div class="bc-as-title">{esc(inputs_summary(inputs))}</div>')

        # ── Single source of truth ────────────────────────────────────────────
    result = data.budget_check(area, budget_val, btype, period, hsize,
                               extra_pct=buffer_pct,
                               allocations=allocations if split_on else None,
                               not_applicable=not_applicable,
                               added_categories=added_categories)
    if "error" in result:
        md(f'<div class="bc-empty"><b>{esc(result["error"])}</b></div>')
        md('<div class="bc-footer"><div>PresyoPH uses PSA household spending and CPI forecast data.</div>'
           '<div>Forecasts are estimates, not financial advice.</div></div>')
        return

    levels = result["levels"]
    level_reached = result["level_reached"]
    per_category = result["per_category"]
    planned_full = result["planned_full"]
    outlook = result["outlook"]
    monthly_budget = result["monthly_budget"]
    recommended_plan = result["recommended_plan"]
    cut_list = result["cut_list"]
    reallocation_moves = result["reallocation_moves"]

    # per-category lookup for Step 2 pills (A1: pills read status from result)
    pcat = {}
    if per_category:
        for r in per_category["rows"]:
            pcat[r["category"]] = r

    tone, headline, support = data.status_banner(result, split_on)

    # ── Step 2 card: Split by category (optional) ─────────────────────────
    with section_card("Step 2: Split by category (optional)", None, icon="edit",
                      key="section_bc_step2"):
        hleft, hright = st.columns([5, 1], vertical_alignment="center")
        with hleft:
            st.toggle("Split my budget by category",
                      key=_K_SPLIT,
                      help="Allocate the whole budget across specific categories instead of treating it as one pot.")
        with hright:
            md(f'<div class="bc-chip">Left to allocate {_money(left_to_allocate)}</div>')

        if budget_raised:
            md(f'<div class="bc-raise">Whole budget raised to {_money(budget_val)} to match your allocations.</div>')

        if not split_on:
            md('<div class="bc-field-help">Optional: assign amounts to categories to see which ones fall short.</div>')
        else:
            # Note above the column headers (A5).
            md(_field_help("Amounts use the same basis as “Budget is for” above."))
            md('<div class="bc-field-label">Essentials</div>')
            hh = st.columns(_SPLIT_COLS, vertical_alignment="center")
            hdrs = ["Category", "Expected", "Your amount", "Progress", "Status", "Not applicable"]
            for col, h in zip(hh, hdrs):
                with col:
                    md(f'<div class="bc-field-label">{h}</div>')
            md(_field_help(""))

            essential_rows = []
            allocated_total = 0.0
            for code in _ESSENTIAL_CODES:
                na = bool(st.session_state.get(_na_key(code), False))
                amt = float(st.session_state.get(_alloc_key(code), 0.0) or 0.0)
                row = pcat.get(code, {})
                expected = row.get("expected", 0.0)
                status = row.get("status", "Enough")
                cols = st.columns(_SPLIT_COLS, vertical_alignment="center")
                with cols[0]:
                    md(f'<div class="bc-field-label">{esc(_cat_label(code))}{_estimate_tag()}</div>')
                with cols[1]:
                    md(f'<div class="bc-field-help">{_money(expected)}</div>')
                with cols[2]:
                    st.number_input(_cat_label(code), min_value=0.0, step=100.0, format="%.0f",
                                    disabled=na,
                                    key=_alloc_key(code),
                                    label_visibility="collapsed",
                                    on_change=_on_allocation_change)
                with cols[3]:
                    ratio = (amt / expected) if expected else 0.0
                    pct = min(100.0, ratio * 100.0)
                    md(f'<div class="bc-progress"><div class="bc-progress-fill" style="width:{pct:.0f}%"></div></div>')
                with cols[4]:
                    cls = {"Enough": "bc-status-ok", "Tight": "bc-status-part", "Short": "bc-status-bad", "N/A": "bc-status-na"}[status]
                    md(f'<span class="bc-pill {cls}">{status}</span>')
                with cols[5]:
                    st.checkbox("Not applicable", value=na, key=_na_key(code),
                                label_visibility="collapsed",
                                on_change=_on_allocation_change)
                if na:
                    not_applicable.append(code)
                else:
                    essential_rows.append((code, amt))
                    allocated_total += amt

            added_categories = list(st.session_state.get(_K_ADDED, []))
            if added_categories:
                md('<div class="bc-field-label">Added categories</div>')
                for code in added_categories:
                    amt = float(st.session_state.get(_alloc_key(code), 0.0) or 0.0)
                    row = pcat.get(code, {})
                    expected = row.get("expected", 0.0)
                    status = row.get("status", "Enough")
                    cols = st.columns(_SPLIT_COLS, vertical_alignment="center")
                    with cols[0]:
                        md(f'<div class="bc-field-label">{esc(_cat_label(code))}{_estimate_tag()}</div>')
                    with cols[1]:
                        md(f'<div class="bc-field-help">{_money(expected)}</div>')
                    with cols[2]:
                        st.number_input(_cat_label(code), min_value=0.0, step=100.0, format="%.0f",
                                        key=_alloc_key(code),
                                        label_visibility="collapsed",
                                        on_change=_on_allocation_change)
                    with cols[3]:
                        ratio = (amt / expected) if expected else 0.0
                        pct = min(100.0, ratio * 100.0)
                        md(f'<div class="bc-progress"><div class="bc-progress-fill" style="width:{pct:.0f}%"></div></div>')
                    with cols[4]:
                        cls = {"Enough": "bc-status-ok", "Tight": "bc-status-part", "Short": "bc-status-bad"}[status]
                        md(f'<span class="bc-pill {cls}">{status}</span>')
                    allocated_total += amt

            md('<div class="bc-field-label">Add other categories</div>')
            st.multiselect("Add other categories",
                           options=_NON_ESSENTIAL_CODES,
                           default=added_categories,
                           format_func=_cat_label,
                           key=_K_ADDED,
                           label_visibility="collapsed")

    # ── Empty state ───────────────────────────────────────────────────────
    if budget_val <= 0:
        md(
            '<div class="bc-hint">'
            '<span class="bc-info-icon">i</span>'
            'Enter a budget greater than zero to see your results.'
            '</div>'
        )
        md('<div class="bc-footer"><div>PresyoPH uses PSA household spending and CPI forecast data.</div>'
           '<div>Forecasts are estimates, not financial advice.</div></div>')
        return

    # ── C1 Status banner ──────────────────────────────────────────────────
    tone_cls = {"good": "good", "tight": "tight", "short": "short"}[tone]
    md(
        f'<div class="bc-banner {tone_cls}">'
        f'<div class="bc-tone-dot bc-tone-{tone_cls}"></div>'
        f'<div class="bc-banner-head">'
        f'<h3 class="bc-banner-headline">{esc(headline)}</h3>'
        f'</div>'
        f'<p class="bc-banner-support">{esc(support)}</p>'
        f'</div>'
    )

    # ── C2 Three tiles ────────────────────────────────────────────────────
    ess_cost = levels["ESSENTIALS"]["cost"]
    ever_cost = levels["EVERYTHING"]["cost"]
    # Level costs cover the whole period, so compare them with the whole-period
    # budget. budget_val is only one month's amount when the type is "Per month".
    period_budget = result["effective_budget"]
    gap = ess_cost - period_budget
    surplus = period_budget - ess_cost
    gap_vs_ever = period_budget - ever_cost
    if gap_vs_ever >= 0:
        ever_txt = f"{_money(gap_vs_ever)} left after covering everything"
    else:
        ever_txt = f"{_money(abs(gap_vs_ever))} short of covering everything"
    period_lbl = _PERIOD_LABELS[period]
    per_month_lbl = "" if period == 1 else f" (about {_money(period_budget / period)} per month)"

    md('<div class="bc-tile-row">')
    md(f'<div class="bc-tile">'
       f'<div class="bc-tile-label">Your budget</div>'
       f'<div class="bc-tile-value">{_money(period_budget)}</div>'
       f'<div class="bc-tile-sub">{period_lbl}{per_month_lbl}</div>'
       f'</div>')
    md(f'<div class="bc-tile">'
       f'<div class="bc-tile-label">Expected cost (essentials)</div>'
       f'<div class="bc-tile-value">{_money(ess_cost)}</div>'
       f'<div class="bc-tile-sub">Everything: {_money(ever_cost)}</div>'
       f'</div>')
    if gap > 0:
        md(f'<div class="bc-tile" style="border-color:#fbc6c2">'
           f'<div class="bc-tile-label" style="color:#b46a00">Gap</div>'
           f'<div class="bc-tile-value" style="color:#b46a00">{_money(gap)}</div>'
           f'<div class="bc-tile-sub" style="color:#b46a00">{ever_txt}</div>'
           f'</div>')
    else:
        md(f'<div class="bc-tile" style="border-color:#E6F2EA">'
           f'<div class="bc-tile-label" style="color:#14532d">Surplus</div>'
           f'<div class="bc-tile-value" style="color:#14532d">{_money(surplus)}</div>'
           f'<div class="bc-tile-sub" style="color:#14532d">{ever_txt}</div>'
           f'</div>')
    md('</div>')

    # ── C3 Needs attention card (split only) ──────────────────────────────
    if split_on:
        attention = data.needs_attention(result)
        if attention:
            with section_card("Needs attention", None, icon="info", key="section_bc_attention"):
                for item in attention:
                    md(f'<div class="bc-sentence">{esc(item["label"])}: expected {_money(item["expected"])}, '
                       f'planned {_money(item["planned"])}, short {_money(item["shortfall"])}.</div>')

    # ── C4 Price outlook ──────────────────────────────────────────────────
    if outlook:
        with section_card("Price outlook", "Next 3 months — expected cost vs your monthly budget.", icon="trend",
                          key="section_bc_outlook"):
            months_lbl = [o["month"] for o in outlook]
            level_costs = [o["level_cost"] for o in outlook]
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=months_lbl, y=level_costs, mode="lines+markers", name="Expected cost",
                line=dict(color="#1F6B4A", width=2), marker=dict(size=6, color="#1F6B4A"),
                hovertemplate="Month %{x}<br>Expected cost: ₱%{y:,.0f}<extra></extra>",
            ))
            fig.add_trace(go.Scatter(
                x=[1, 2, 3], y=[monthly_budget] * 3, mode="lines", name="Monthly budget",
                line=dict(color="#6B7A72", width=2, dash="dot"),
                hovertemplate="Month %{x}<br>Monthly budget: ₱%{y:,.0f}<extra></extra>",
            ))
            fig.update_layout(
                showlegend=True,
                margin=dict(l=8, r=8, t=24, b=8),
                height=150,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
                            font=dict(size=10, color="#6B7A72")),
            )
            fig.update_xaxes(title=None, tickvals=[1, 2, 3], ticktext=["Month 1", "Month 2", "Month 3"],
                             tickfont=dict(size=10, color="#6B7A72"), showgrid=False, zeroline=False)
            fig.update_yaxes(title="Pesos (₱)", title_font=dict(size=10, color="#6B7A72"),
                             tickformat=",.0f", tickprefix="₱", showgrid=True, gridcolor="#eef4ef",
                             zeroline=False, tickfont=dict(size=9.5, color="#6B7A72"))
            st.plotly_chart(fig, config={"displayModeBar": False}, use_container_width=True)

            gap_widens = result["gap_change_m1_to_m3"] > 0
            first_gap_month = result["first_gap_month"]
            all_covered = all(o["gap"] == 0 for o in outlook)
            if all_covered:
                rise = outlook[2]["level_cost"] - outlook[0]["level_cost"]
                outlook_sent = (f"Your budget still covers expected costs through Month 3; "
                                f"costs rise about {_money(rise)} by then.")
            elif first_gap_month is not None:
                first_m = "Month 1" if first_gap_month == 1 else f"Month {first_gap_month}"
                if gap_widens:
                    outlook_sent = (f"Prices are forecast to widen your gap by about "
                                    f"{_money(result['gap_change_m1_to_m3'])} per month by Month 3.")
                else:
                    outlook_sent = (f"Your gap first opens in {first_m} and stays about "
                                    f"the same through Month 3.")
            else:
                outlook_sent = ("Your expected cost stays at or below your monthly budget "
                                "across the next 3 months.")
            md(f'<div class="bc-sentence">{esc(outlook_sent)}</div>')

    # ── C5 Suggestions tabs ───────────────────────────────────────────────
    tab_names = ["Recommended plan", "What to cut or delay"]
    if split_on:
        tab_names.append("Move money")
    tabs = st.tabs(tab_names)

    with tabs[0]:
        md('<div class="bc-suggestions">')
        plan_rows = []
        for c in recommended_plan["categories"]:
            change = c["change"]
            change_txt = ""
            if change is not None:
                sign = "+" if change > 0 else ""
                change_txt = f"{sign}{_money(change)}"
            row = {
                "Category": esc(c["label"]),
                "Expected": _money(c["expected"]),
                "Suggested": _money(c["suggested"]),
            }
            if split_on:
                row["Your plan"] = _money(planned_full.get(c["category"], 0.0))
                row["Change"] = change_txt
            else:
                row["Change"] = change_txt
            plan_rows.append(row)
        # Savings / buffer as last row (A4).
        if recommended_plan["savings"] > 0:
            plan_rows.append({
                "Category": "Savings / buffer",
                "Expected": "—",
                "Suggested": _money(recommended_plan["savings"]),
                **({"Your plan": "—", "Change": "—"} if split_on else {}),
            })
        col_config = {
            "Category": st.column_config.TextColumn("Category", help="Estimated from average family spending and assumed category shares. Not official category data."),
            "Expected": st.column_config.TextColumn("Expected", help="Estimated from average family spending and assumed category shares. Not official category data."),
            "Suggested": st.column_config.TextColumn("Suggested", help="Estimated from average family spending and assumed category shares. Not official category data."),
            "Change": st.column_config.TextColumn("Change"),
        }
        if split_on:
            col_config["Your plan"] = st.column_config.TextColumn("Your plan")
        st.dataframe(plan_rows, hide_index=True, use_container_width=True,
                     column_config=col_config)
        md('<div class="bc-caption">Based on average household spending. Adjust to your situation.</div>')
        md('</div>')

    with tabs[1]:
        md('<div class="bc-suggestions">')
        if cut_list:
            cut_rows = []
            for c in cut_list:
                cut_rows.append({
                    "Category": esc(c["label"]),
                    "Amount": _money(c["amount"]),
                })
            st.dataframe(cut_rows, hide_index=True, use_container_width=True,
                         column_config={
                             "Category": st.column_config.TextColumn("Category"),
                             "Amount": st.column_config.TextColumn("Amount"),
                         })
        else:
            md('<div class="bc-sentence">Nothing needs cutting — your essentials are covered.</div>')
        md('</div>')

    if split_on:
        with tabs[2]:
            md('<div class="bc-suggestions">')
            if reallocation_moves and reallocation_moves["moves"]:
                for m in reallocation_moves["moves"]:
                    md(f'<div class="bc-sentence">Move {_money(m["amount"])} from '
                       f'{esc(_cat_label(m["from"]))} to {esc(_cat_label(m["to"]))}.</div>')
            rem = reallocation_moves["remaining_shortfall"] if reallocation_moves else 0.0
            if rem > 0:
                md(f'<div class="bc-sentence" style="color:#E4572E">Still {_money(rem)} short; you would need '
                   f'{_money(rem)} more to fund the short essentials.</div>')
            elif reallocation_moves and not reallocation_moves["moves"]:
                md('<div class="bc-sentence">Your essentials are already covered by your allocations.</div>')
            md('</div>')

    # ── C6 Category breakdown expander ────────────────────────────────────
    with st.expander("See category breakdown", expanded=False):
        l1, l2 = st.columns([3, 1], vertical_alignment="center")
        with l1:
            md('<span class="bc-chip">Essentials included</span>')
        with l2:
            level_choice = st.segmented_control("Level", ["ESSENTIALS", "EVERYTHING"],
                                                default="ESSENTIALS", key="bc_breakdown_level",
                                                format_func=lambda n: LEVEL_DISPLAY[n],
                                                label_visibility="collapsed")

        sel_rows = levels[level_choice]["cat_rows"]
        # ONE stacked expected-cost bar vs ONE your-budget bar (C6).
        cat_labels = [r["label"] for r in sel_rows] + ["Your budget"]
        cat_costs = [r["expected_cost"] for r in sel_rows] + [result["effective_budget"]]
        cat_colors = ["#C9D6D2"] * len(sel_rows) + ["#1F6B4A"]

        fig = go.Figure()
        fig.add_trace(go.Bar(
            y=cat_labels, x=cat_costs, orientation="h", name="Expected cost vs budget",
            marker_color=cat_colors,
            hovertemplate="%{y}<br>₱%{x:,.0f}<extra></extra>",
        ))
        fig.update_layout(
            showlegend=True,
            margin=dict(l=10, r=10, t=8, b=8),
            height=max(200, 34 * len(cat_labels) + 40),
        )
        fig.update_yaxes(autorange="reversed", title=None, tickfont=dict(size=11, color="#14261D"),
                         showgrid=False, zeroline=False)
        fig.update_xaxes(title="Pesos (₱)", title_font=dict(size=11, color="#6B7A72"),
                         tickformat=",.0f", tickprefix="₱", showgrid=True, gridcolor="#eef4ef",
                         zeroline=False, tickfont=dict(size=10, color="#6B7A72"))
        st.plotly_chart(fig, config={"displayModeBar": False}, use_container_width=True)

        df_rows = []
        for r in sel_rows:
            df_rows.append({
                "Category": esc(r["label"]),
                "Expected": _money(r["expected_cost"]),
                "Share": f'{r["share_pct"]:.0f}%',
                "Your budget at this mix": _money(result["effective_budget"] * r["share_pct"] / 100.0),
            })
        total_cost = levels[level_choice]["cost"]
        df_rows.append({
            "Category": "Total",
            "Expected": _money(total_cost),
            "Share": "100%",
            "Your budget at this mix": _money(result["effective_budget"]),
        })
        st.dataframe(df_rows, hide_index=True, use_container_width=True,
                     column_config={
                         "Category": st.column_config.TextColumn("Category"),
                         "Expected": st.column_config.TextColumn("Expected"),
                         "Share": st.column_config.TextColumn("Share"),
                         "Your budget at this mix": st.column_config.TextColumn("Your budget at this mix"),
                     })
        md(f'<div class="bc-sentence" style="margin-top:6px">Total expected cost for {esc(LEVEL_DISPLAY[level_choice])}: '
           f'{_money(total_cost)} (full period).</div>')

    # ── How this was estimated ────────────────────────────────────────────
    with st.expander("How this was estimated", expanded=False):
        used_national_fies = result.get("used_national_fies", False)
        cpi_region = result.get("cpi_region", area)
        extra_pct = result["extra_pct"]
        src_region_note = (f"(national figure used for {area_label(area)})" if used_national_fies else "")
        note = (f"Each level scopes the FIES 2023 average household expenditure to a fixed set of CPI "
                f"categories, CPI-adjusted from {sources.FIES_YEAR} to {month_label(latest_month)} using "
                f"{cpi_region} CPI, and scaled by household size {hsize} (vs average {AVG_HOUSEHOLD_SIZE} "
                f"— an assumption; FIES gives per-family, not per-person, costs). Months 2-3 are grown by the "
                f"CPI forecast; an extra price rise of {extra_pct:.0f}% is applied if set. "
                f"{src_region_note} Per-category costs are estimated from assumed expenditure shares "
                f"(estimates, not official category data). Essentials = "
                f'{", ".join(_short_label(c) for c in data.ESSENTIALS)}; Everything = all 13 CPI categories. '
                f'Category amounts are estimates based on assumed shares of average family spending, not official category data.')
        md(f'<div class="bc-note">{esc(note)}</div>')
        if split_on:
            md(f'<div class="bc-note"><b>Split mode:</b> allocations are compared against expected '
               f'costs (Enough ≥ 100%, Tight 90–99%, Short < 90%). Not-applicable essentials are '
               f'excluded from totals and never count as shortfalls. The recommended plan funds '
               f'essentials first, then splits any remainder across added categories.</div>')


render()
