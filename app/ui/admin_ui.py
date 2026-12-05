"""Shared parts of the admin pages: formatting, page header, calculation preview and records management.

Used by app/pages/admin_dashboard.py (summary cards and CPI data entry) and
app/pages/admin_records.py (CPI Records Management).
"""

import calendar

import pandas as pd
import streamlit as st

from app.ui import auth, shell
from app.ui.components import esc, md, section_card
from app.ui.layout import area_label
from backend import admin_records as ar
from backend.data import _category_label

MONTHS = list(range(1, 13))


# ── Formatting ──────────────────────────────────────────────────────────────

def category_label(name):
    code = name.split(" - ")[0]
    return f"{code} · {_category_label(name)}"


def fmt_cpi(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".") if pd.notna(value) else "—"


def fmt_pp(value):
    return f"₱{value:.2f}" if pd.notna(value) else "—"


def fmt_inflation(value):
    return f"{value:.1f}%" if value is not None and pd.notna(value) else ar.INSUFFICIENT


def period_label(date):
    return pd.Timestamp(date).strftime("%b %Y")


# ── Page parts ──────────────────────────────────────────────────────────────

def header(user, title, subtitle):
    with st.container(key="adm_header"):
        left, right = st.columns([4.2, 1], vertical_alignment="center", gap="medium")
        with left:
            shell.page_header(title, subtitle)
        with right:
            md(f'<div class="pp-admin-user">Signed in as <b>{esc(user)}</b></div>')
            if st.button("Log out", icon=":material/logout:", use_container_width=True, key="adm_logout"):
                auth.logout()
                st.session_state["_goto"] = "home"
                st.rerun()


LARGE_MONTHLY_CHANGE = 5.0   # % change in CPI from last month that is worth double-checking


def comparison_notes(result):
    """Plain-language comparison of each indicator with last month, as (text, tone) pairs.

    Tones: "worse" (prices up / peso buys less), "better", "same", "none".
    The CPI note also returns a warning when the change from last month is unusually large.
    """
    month = period_label(result["last_month_date"])
    last_cpi = result["last_month_cpi"]
    if last_cpi is None:
        missing = (f"No CPI for {month} to compare with.", "none")
        return {"cpi": missing, "purchasing_power": missing, "inflation": missing, "warning": None}

    # CPI
    change = round(result["cpi"] - last_cpi, 2)
    pct = change / last_cpi * 100
    if change > 0:
        cpi_note = (f"Up from {fmt_cpi(last_cpi)} in {month} (+{pct:.1f}%). Prices went up.", "worse")
    elif change < 0:
        cpi_note = (f"Down from {fmt_cpi(last_cpi)} in {month} ({pct:.1f}%). Prices went down.", "better")
    else:
        cpi_note = (f"Same as {fmt_cpi(last_cpi)} in {month}. Prices did not change.", "same")
    warning = (f"This is a {abs(pct):.1f}% change in one month, which is unusually large. "
               "Please double-check the CPI value." if abs(pct) > LARGE_MONTHLY_CHANGE else None)

    # Purchasing power
    pp, last_pp = result["purchasing_power"], result["last_month_purchasing_power"]
    if pp < last_pp:
        pp_note = (f"Down from {fmt_pp(last_pp)} in {month}. The peso buys less than last month.", "worse")
    elif pp > last_pp:
        pp_note = (f"Up from {fmt_pp(last_pp)} in {month}. The peso buys more than last month.", "better")
    else:
        pp_note = (f"Same as {fmt_pp(last_pp)} in {month}. The peso buys about the same.", "same")

    # Inflation
    infl, last_infl = result["inflation"], result["last_month_inflation"]
    if infl is None:
        infl_note = (f"Needs the CPI for {period_label(result['previous_date'])}, which is not in the data.",
                     "none")
    elif last_infl is None:
        infl_note = (f"No inflation figure for {month} to compare with.", "none")
    else:
        if infl > last_infl:
            direction, tone = f"Up from {last_infl:.1f}% in {month}.", "worse"
        elif infl < last_infl:
            direction, tone = f"Down from {last_infl:.1f}% in {month}.", "better"
        else:
            direction, tone = f"Same as {last_infl:.1f}% in {month}.", "same"
        if infl < 0:
            meaning = "Prices are lower than a year ago."
        elif infl > last_infl:
            meaning = "Prices are rising faster."
        elif infl < last_infl:
            meaning = "Prices are still rising, but more slowly."
        else:
            meaning = "Prices are rising at the same pace."
        infl_note = (f"{direction} {meaning}", tone)

    return {"cpi": cpi_note, "purchasing_power": pp_note, "inflation": infl_note, "warning": warning}


# Arrows follow the number: CPI and inflation go up when things get worse; purchasing power goes down.
_ARROWS = {"same": "●", "none": "–"}


def preview_table(result):
    notes = comparison_notes(result)
    rows = [
        ("Consumer Price Index (CPI)", fmt_cpi(result["cpi"]), notes["cpi"], "▲", "▼"),
        ("Purchasing Power of Peso", fmt_pp(result["purchasing_power"]), notes["purchasing_power"], "▼", "▲"),
        ("Inflation Rate", fmt_inflation(result["inflation"]), notes["inflation"], "▲", "▼"),
    ]
    body = ""
    for label, value, (text, tone), worse_arrow, better_arrow in rows:
        marker = {"worse": worse_arrow, "better": better_arrow}.get(tone, _ARROWS.get(tone, ""))
        body += (f"<tr><td>{esc(label)}</td><td style='text-align:right;font-weight:700'>{esc(value)}</td>"
                 f"<td><span class='pp-cmp pp-cmp-{tone}'>{marker}</span> {esc(text)}</td></tr>")
    md('<table class="pp-admin-table" style="margin-bottom:0.6rem"><thead><tr><th>Indicator</th>'
       '<th style="text-align:right">Value</th><th>Compared with last month</th></tr></thead>'
       f'<tbody>{body}</tbody></table>')
    if notes["warning"]:
        md(f'<div class="pp-cmp-warning">⚠ {esc(notes["warning"])}</div>')
    else:
        md('<div style="height:0.5rem"></div>')


def flash():
    """Show the message left by the last save, edit or delete."""
    message = st.session_state.pop("adm_flash", None)
    if message:
        st.success(message, icon=":material/check_circle:")


@st.dialog("Delete this CPI record?")
def confirm_delete(record):
    md(f"<p><b>{esc(period_label(record['date']))}</b> · {esc(area_label(record['area']))} · "
       f"{esc(_category_label(record['category']))} · CPI {esc(fmt_cpi(record['cpi']))}</p>"
       "<p>This removes its CPI, inflation and purchasing power from the database and the public "
       "dashboard. It cannot be undone.</p>")
    yes, no = st.columns(2)
    if yes.button("Delete", type="primary", use_container_width=True, key="adm_confirm_delete"):
        try:
            ar.delete_record(record["record_id"])
        except Exception as err:
            st.error(str(err))
            return
        st.session_state["adm_flash"] = f"Deleted the {period_label(record['date'])} record."
        st.session_state.pop("adm_selected", None)
        st.rerun()
    if no.button("Cancel", use_container_width=True, key="adm_cancel_delete"):
        st.rerun()


def record_actions(record):
    md(f'<div class="pp-filter-label" style="margin:1.5rem 0 0.5rem">Selected record: '
       f'{esc(period_label(record["date"]))} · {esc(area_label(record["area"]))} · '
       f'{esc(_category_label(record["category"]))}</div>')
    action = st.segmented_control("Action", ["View", "Edit", "Delete"], default="View",
                                  key=f"adm_action_{record['record_id']}", label_visibility="collapsed")

    if action == "View":
        details = {
            "Reference period": record["date"].strftime("%B %Y"),
            "Region/Area": area_label(record["area"]),
            "CPI category": record["category"],
            "CPI value": fmt_cpi(record["cpi"]),
            "Purchasing power of peso": fmt_pp(record["purchasing_power"]),
            "Inflation rate": fmt_inflation(record["inflation"]),
            "Submitted by": record["submitted_by"],
            "Date submitted": record["submitted_at"].strftime("%b %d, %Y %I:%M %p"),
            "Last edited": record["updated_at"].strftime("%b %d, %Y %I:%M %p")
            if pd.notna(record["updated_at"]) else "Not edited",
        }
        body = "".join(f"<tr><td style='color:var(--muted)'>{esc(k)}</td><td><b>{esc(v)}</b></td></tr>"
                       for k, v in details.items())
        md(f'<table class="pp-admin-table">{body}</table>')

    elif action == "Edit":
        key = f"adm_edit_cpi_{record['record_id']}"
        new_cpi = st.number_input("New CPI value (2018 = 100)", min_value=0.0, max_value=ar.CPI_MAX,
                                  value=float(record["cpi"]), step=0.1, format="%.2f", key=key)
        preview_table(ar.calculate(record["area_id"], record["category_id"], record["date"], new_cpi))
        md('<div class="pp-chart-note" style="margin:0.25rem 0 1rem">Saving recalculates purchasing power and inflation for this month, '
           'and the inflation of the same month next year if it has been entered.</div>')
        if st.button("Save changes", type="primary", icon=":material/save:", key="adm_save_edit",
                     disabled=abs(new_cpi - float(record["cpi"])) < 1e-9):
            try:
                ar.update_record(record["record_id"], new_cpi)
            except Exception as err:
                st.error(str(err))
            else:
                st.session_state["adm_flash"] = (f"Updated the {period_label(record['date'])} record to "
                                                 f"CPI {fmt_cpi(new_cpi)}.")
                st.rerun()

    elif action == "Delete":
        if ar.can_delete(record):
            md('<div class="pp-chart-note" style="margin:0.25rem 0 1rem">Deleting removes this month from the public dashboard too.</div>')
            if st.button("Delete record…", icon=":material/delete:", key="adm_delete"):
                confirm_delete(record)
        else:
            st.info("Only the latest month of an area and category can be deleted, so the series is left "
                    "without gaps. Delete the later months first.", icon=":material/info:")


def records_management():
    records = ar.list_records()
    with section_card("CPI Records Management", "Every record submitted through the Admin Dashboard, newest first. "
                      "Select a row to view, edit or delete it.", icon="file",
                      right=f"{len(records):,} record{'' if len(records) == 1 else 's'}"):
        if records.empty:
            md('<div class="pp-empty">No records yet. Records you save under CPI Data Entry appear here.</div>')
            return

        f1, f2, f3, f4, f5 = st.columns([1.6, 0.8, 0.9, 1.4, 1.4])
        search = f1.text_input("Search", placeholder="Area, category, CPI or user", key="adm_search")
        year = f2.selectbox("Year", ["All"] + sorted(records["date"].dt.year.unique(), reverse=True),
                            key="adm_f_year")
        month = f3.selectbox("Month", ["All"] + MONTHS,
                             format_func=lambda m: m if m == "All" else calendar.month_abbr[m], key="adm_f_month")
        region = f4.selectbox("Region/Area", ["All"] + sorted(records["area"].unique()),
                              format_func=lambda a: a if a == "All" else area_label(a), key="adm_f_area")
        category = f5.selectbox("CPI Category", ["All"] + sorted(records["category"].unique()),
                                format_func=lambda c: c if c == "All" else category_label(c), key="adm_f_cat")

        view = records
        if year != "All":
            view = view[view["date"].dt.year == year]
        if month != "All":
            view = view[view["date"].dt.month == month]
        if region != "All":
            view = view[view["area"] == region]
        if category != "All":
            view = view[view["category"] == category]
        if search.strip():
            needle = search.strip().lower()
            haystack = (view["area"] + " " + view["category"] + " " + view["submitted_by"] + " "
                        + view["cpi"].map(fmt_cpi) + " " + view["date"].dt.strftime("%B %Y")).str.lower()
            view = view[haystack.str.contains(needle, regex=False)]

        if view.empty:
            md('<div class="pp-empty">No records match these filters.</div>')
            return

        table = pd.DataFrame({
            "Reference Period": view["date"].dt.strftime("%b %Y"),
            "Region/Area": view["area"].map(area_label),
            "CPI Category": view["category"].map(category_label),
            "CPI Value": view["cpi"].map(fmt_cpi),
            "Purchasing Power of Peso": view["purchasing_power"].map(fmt_pp),
            "Inflation Rate": view["inflation"].map(fmt_inflation),
            "Date Submitted": view["submitted_at"].dt.strftime("%b %d, %Y %I:%M %p"),
        })
        event = st.dataframe(table, hide_index=True, use_container_width=True, on_select="rerun",
                             selection_mode="single-row", key="adm_records_table")
        rows = event.selection.rows if event and event.selection else []
        if rows:
            record = view.iloc[rows[0]]
            record_actions(record)
        else:
            md('<div class="pp-chart-note" style="margin:0;padding:0.75rem 0 0.4rem">Select a row to view, edit or delete it.</div>')
