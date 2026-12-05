"""Admin Dashboard: summary cards and CPI data entry with a live calculation preview.

Only registered in the app's navigation for a logged-in admin (see streamlit_app.py),
and it checks the login again here. Submitted records are managed on the CPI Records
page (admin_records.py). All database work is in backend/admin_records.py.
"""

import calendar

import pandas as pd
import streamlit as st

from app.ui import auth
from app.ui.admin_ui import (MONTHS, category_label, flash, fmt_cpi, fmt_pp, header, period_label,
                             preview_table)
from app.ui.components import esc, md, mini_card, section_card
from app.ui.layout import area_label
from backend import admin_records as ar
from backend.data import _category_label


def summary_cards():
    info = ar.summary()
    latest = info["latest"]
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        mini_card("Total CPI records submitted", f"{info['count']:,}", "Admin entries",
                  "PSA data not counted")
    if latest is None:
        for col, label in ((c2, "Latest CPI value"), (c3, "Latest purchasing power"),
                           (c4, "Latest inflation rate")):
            with col:
                mini_card(label, "—", "", "No records yet")
        return
    with c2:
        mini_card("Latest CPI value", fmt_cpi(latest["cpi"]), period_label(latest["date"]), "2018 = 100")
    with c3:
        mini_card("Latest purchasing power", fmt_pp(latest["purchasing_power"]),
                  period_label(latest["date"]), "100 ÷ CPI")
    with c4:
        value = latest["inflation"]
        mini_card("Latest inflation rate", f"{value:.1f}%" if pd.notna(value) else "—",
                  period_label(latest["date"]), "Year on year" if pd.notna(value) else "No data a year earlier")
    md(f'<div class="pp-chart-note pp-admin-latest">Latest record: '
       f'<b>{esc(latest["date"].strftime("%B %Y"))}</b> · {esc(area_label(latest["area"]))} · '
       f'{esc(_category_label(latest["category"]))}, submitted by {esc(latest["submitted_by"])} on '
       f'{esc(latest["submitted_at"].strftime("%b %d, %Y %I:%M %p"))}.</div>')


def _set_next_month():
    """When the area or category changes, move the period to the next month to enter."""
    area_id, category_id = st.session_state.get("adm_area"), st.session_state.get("adm_category")
    if area_id is None or category_id is None:
        return
    nxt = ar.next_month(area_id, category_id)
    if nxt is not None:
        st.session_state["adm_year"] = nxt.year
        st.session_state["adm_month"] = nxt.month


def data_entry(user, areas, categories):
    with section_card("CPI Data Entry", "Choose where and when, enter the CPI, and check the calculated "
                      "values before saving.", icon="file"):
        area_ids = areas["area_id"].tolist()
        area_names = dict(zip(areas["area_id"], areas["name"]))
        cat_ids = categories["category_id"].tolist()
        cat_names = dict(zip(categories["category_id"], categories["name"]))

        if "adm_area" not in st.session_state:
            st.session_state["adm_area"] = area_ids[0]
            st.session_state["adm_category"] = cat_ids[0]
            _set_next_month()
        if st.session_state.pop("adm_reset_form", False):
            # After a save: clear the CPI box and move to the next month (before the widgets are drawn).
            st.session_state["adm_cpi"] = None
            _set_next_month()

        c1, c2 = st.columns(2)
        area_id = c1.selectbox("Region/Area", area_ids, format_func=lambda i: area_label(area_names[i]),
                               key="adm_area", on_change=_set_next_month)
        category_id = c2.selectbox("CPI Category", cat_ids, format_func=lambda i: category_label(cat_names[i]),
                                   key="adm_category", on_change=_set_next_month)

        nxt = ar.next_month(area_id, category_id)
        years = list(range(2018, (nxt.year if nxt is not None else 2026) + 2))
        c3, c4, c5 = st.columns([1, 1, 1.4])
        year = c3.selectbox("Reference Year", years, key="adm_year")
        month = c4.selectbox("Reference Month", MONTHS, format_func=lambda m: calendar.month_name[m],
                             key="adm_month")
        cpi_value = c5.number_input("CPI Value (2018 = 100)", min_value=0.0, max_value=ar.CPI_MAX,
                                    value=None, step=0.1, format="%.2f", key="adm_cpi",
                                    placeholder="e.g. 139.2")
        if nxt is not None:
            md(f'<div class="pp-chart-note" style="margin-top:0.35rem">Next month to enter for this area and category: '
               f'<b>{nxt:%B %Y}</b> (latest saved: {nxt - pd.offsets.MonthBegin(1):%B %Y}).</div>')

        md('<div class="pp-filter-label" style="margin:1.25rem 0 0.5rem">Calculation preview</div>')
        if cpi_value is None:
            md('<div class="pp-empty">Enter a CPI value to see the purchasing power and inflation rate.</div>')
            return

        date = pd.Timestamp(year=int(year), month=int(month), day=1)
        result = ar.calculate(area_id, category_id, date, cpi_value)
        preview_table(result)

        errors = ar.validate_new(area_id, category_id, year, month, cpi_value)
        for message in errors:
            st.warning(message, icon=":material/warning:")
        if cat_names[category_id] != ar.ALL_ITEMS:
            md('<div class="pp-chart-note" style="margin:0.25rem 0 1rem">PSA publishes purchasing power for All Items only, so for this '
               'category it is shown here but not added to the public purchasing power figures.</div>')

        if st.button("Save CPI record", type="primary", icon=":material/save:", disabled=bool(errors),
                     key="adm_save"):
            try:
                ar.save_new(area_id, category_id, year, month, cpi_value, user)
            except ValueError as err:
                st.error(str(err))
            except Exception as err:
                st.error(f"The record could not be saved: {err}")
            else:
                st.session_state["adm_flash"] = (
                    f"Saved {date:%B %Y} CPI {fmt_cpi(cpi_value)} for {area_label(area_names[area_id])} · "
                    f"{_category_label(cat_names[category_id])}. The public dashboard now shows it.")
                st.session_state["adm_reset_form"] = True
                st.rerun()


def render():
    user = auth.require_admin()
    ar.ensure_table()
    header(user, "Admin Dashboard", "Add CPI records. Saved values appear on the public dashboard right away.")
    flash()
    summary_cards()
    data_entry(user, ar.areas(), ar.categories())
    st.page_link("pages/admin_records.py", label="View and manage submitted records in CPI Records",
                 icon=":material/table_view:")


render()
