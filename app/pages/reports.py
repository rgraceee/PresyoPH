"""Supporting screen: Reports."""

from datetime import datetime

import pandas as pd
import streamlit as st

from app.ui import shell, tokens
from app.ui.components import section_card
from app.ui.layout import area_label, area_options, month_label, month_options
from app.ui.pdf_export import build_report_data, _generate_filename
from app.pages.report_calculations import REPORT_TYPES, BUILDERS
from backend import data


def build_report(kind, month, area):
    findings, table = BUILDERS[kind](month, area)
    coverage = "Next 12 months" if kind == REPORT_TYPES[4] else month_label(month)
    scope = "All regions" if kind in (REPORT_TYPES[3], REPORT_TYPES[4]) else area_label(area)
    now = datetime.now()

    # Generate PDF
    pdf_data = build_report_data(kind, month, area)

    # Generate filename
    period_slug = coverage.replace(" ", "_").replace(",", "")
    filename = _generate_filename(kind, scope, period_slug)

    return {"id": now.strftime("%Y%m%d%H%M%S%f"), "kind": kind, "coverage": coverage, "scope": scope,
            "generated": now, "findings": findings, "table": table, "pdf_data": pdf_data, "filename": filename}


def render():
    shell.page_header("Reports", "Generate and download PresyoPH analytics reports from the latest PSA data.",
                      shell.pill("Built from the same data as the dashboard", dot=True))
    reports = st.session_state.setdefault("reports", [])

    with section_card("Generate a new report", "Choose the report scope and coverage below.", icon="file"):
        c1, c2, c3, c4 = st.columns([1.6, 1.3, 1.6, 1.0], vertical_alignment="bottom")
        kind = c1.selectbox("Report Type", REPORT_TYPES, key="rep_kind")
        months = month_options("inflation")[1:]
        month = c2.selectbox("Date Period", list(reversed(months)), format_func=month_label, key="rep_month")
        needs_area = kind in REPORT_TYPES[:3]
        area = c3.selectbox("Region", area_options(), format_func=area_label, key="rep_area", disabled=not needs_area)
        generate = c4.button("Generate Report", type="primary", use_container_width=True)
    if generate:
        with st.spinner("Building report…"):
            try:
                reports.insert(0, build_report(kind, month, area if needs_area else data.NATIONAL))
                st.session_state["rep_selected"] = reports[0]["id"]
                st.toast("Report generated.", icon=":material/check_circle:")
            except ValueError as err:
                st.error(f"Could not build this report: {err}")

    left, right = st.columns([2.2, 1])
    with left:
        with section_card("Recent Reports", "Reports generated in this session", right=f"{len(reports)} reports"):
            if not reports:
                st.info("No reports yet. Choose a report type above and select Generate Report.", icon=":material/description:")
            for r in reports:
                c = st.columns([2.4, 1.2, 1.3, 2.0], vertical_alignment="center")
                c[0].markdown(f"**{r['kind']}**  \n<small>{shell.esc(r['scope'])}</small>", unsafe_allow_html=True)
                c[1].markdown(f"<small>{r['generated']:%b %d, %Y}</small>", unsafe_allow_html=True)
                c[2].markdown(f"<small>{shell.esc(r['coverage'])}</small>", unsafe_allow_html=True)
                with c[3]:
                    btn_cols = st.columns([1, 1.3], vertical_alignment="center", gap="small")
                    if btn_cols[0].button("View", key=f"view_{r['id']}", use_container_width=True):
                        st.session_state["rep_selected"] = r["id"]
                    btn_cols[1].download_button("Download", r["pdf_data"], file_name=r["filename"], mime="application/pdf",
                                              key=f"dl_{r['id']}", type="primary", use_container_width=True)
    with right:
        with section_card("Report Details", icon="file"):
            chosen = next((r for r in reports if r["id"] == st.session_state.get("rep_selected")), None)
            if chosen is None:
                st.caption("Select View beside a recent report to see its details.")
            else:
                st.markdown(f"**{chosen['kind']}**  \n{chosen['coverage']} · {chosen['scope']}")
                for f in chosen["findings"]:
                    st.markdown(f"- {f}")
                st.download_button("Download PDF Report", chosen["pdf_data"], file_name=chosen["filename"], mime="application/pdf",
                                   key=f"pdf_{chosen['id']}", type="primary")
    chosen = next((r for r in reports if r["id"] == st.session_state.get("rep_selected")), None)
    if chosen is not None:
        with section_card(chosen["kind"], f"{chosen['coverage']} · {chosen['scope']}", right="Data"):
            st.dataframe(chosen["table"], hide_index=True)


render()