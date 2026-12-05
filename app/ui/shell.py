"""The PresyoPH app shell and shared UI pieces (sidebar, top bar, footer).

All presentational helpers are sourced from app.ui.components; this module
owns the shell layout (sidebar, topbar, footer) and re-exports helpers so the
page modules keep importing `shell.kpi_card`, `shell.chip`, etc. unchanged.
"""

import base64
import html
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from app.ui import design, queries
from app.ui.components import (
    ICONS, chip, esc, filter_stat, filter_title, filter_bar, insight_card, kpi_card, md,
    mini_card, page_header, panel_header, pill, ranked_list, rank_color,
    rank_legend, quote_card, section_card,
)
from app.ui.layout import month_label
from backend import data

APP_DIR = Path(__file__).resolve().parent
ASSETS = APP_DIR / "assets"
STATIC = APP_DIR / "static"

NAV = [
    ("home", "Dashboard", ":material/home:"),
    ("trends", "Price Trends", ":material/trending_up:"),
    ("categories", "Household Necessities", ":material/shopping_basket:"),
    ("finances", "Purchasing Power", ":material/account_balance_wallet:"),
    ("regional", "Household Analysis", ":material/groups:"),
    ("budget_check", "Budget Check", ":material/attach_money:"),
    ("forecasting", "Forecasting", ":material/calendar_month:"),
    ("reports", "Reports", ":material/description:"),
    ("explorer", "Data Explorer", ":material/table_chart:"),
    ("about", "About / Methodology", ":material/info:"),
]
NAV_DIVIDER_BEFORE = "explorer"
SEARCH_KEY = "global_search"

MAIN_GROUP = ["home", "trends", "categories", "finances", "regional", "budget_check", "forecasting"]
MANAGE_GROUP = ["reports", "explorer", "about"]


def _nav_label_icon(key):
    for k, label, icon in NAV:
        if k == key:
            return label, icon
    readable = key.replace("_", " ").title()
    return readable, ":material/help:"


def greeting():
    hour = datetime.now(ZoneInfo("Asia/Manila")).hour
    return "Good morning!" if hour < 12 else "Good afternoon!" if hour < 18 else "Good evening!"


def _asset_uri(*names):
    for name in names:
        path = ASSETS / name
        if path.exists():
            mime = {"svg": "image/svg+xml", "png": "image/png"}.get(path.suffix.lstrip("."), "application/octet-stream")
            return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"
    return None


def inject_css():
    st.markdown(f"<style>{design.CSS}</style>", unsafe_allow_html=True)


def sidebar(pages):
    logo = _asset_uri("logo.svg", "logo.png")
    with st.sidebar:
        with st.container(key="sidebar_container"):
            md(f'{f"<img src={chr(34)}{logo}{chr(34)} alt={chr(34)}{chr(34)}>" if logo else ""}'
               '<div class="pp-brand">'
               '<div class="pp-word">PRESYOPH</div></div>'
               '<div class="pp-nav-gap"></div>')

            md('<div class="pp-nav-group">Main</div>')
            for key in MAIN_GROUP:
                label, icon = _nav_label_icon(key)
                st.page_link(pages[key], label=label, icon=icon)

            md('<div class="pp-nav-sep"></div>')
            md('<div class="pp-nav-group">Manage</div>')
            for key in MANAGE_GROUP:
                label, icon = _nav_label_icon(key)
                st.page_link(pages[key], label=label, icon=icon)

            md('<div class="pp-nav-sep"></div>')
            md('<div class="pp-nav-group">Admin</div>')
            if "admin" in pages:
                st.page_link(pages["admin"], label="Admin Dashboard", icon=":material/admin_panel_settings:")
                st.page_link(pages["admin_records"], label="CPI Records", icon=":material/table_view:")
            else:
                st.page_link(pages["login"], label="Login", icon=":material/login:")


def _go(target, state):
    st.session_state.update(state)
    st.session_state["_goto"] = target
    st.session_state[SEARCH_KEY] = ""


def _matches(query):
    found = [(f"Page: {label}", key, {}) for key, label, _ in NAV if query in label.lower()]
    for label in data.list_categories()["label"]:
        if query in label.lower():
            found.append((f"Category: {label}", "categories", {"cat_select": label}))
    for region in data.list_areas("region"):
        if query in region.lower():
            found.append((f"Region: {region}", "regional",
                          {"reg_group": queries.region_group_of(region), "reg_region": region}))
    return found[:7]


def _notices():
    last = data.get_date_range("cpi")[1]
    latest = data.get_latest()
    top = data.get_top_category()
    info = data.get_model_info()
    return [
        ("Data updated", f"PSA figures run through {month_label(last)}."),
        ("Prices", f"CPI is {latest['cpi']['value']:.1f} ({latest['cpi']['change']:+.1f} from last month); "
                   f"inflation is {latest['inflation']['value']:.1f}%."),
        ("Biggest category rise", f"{top['label']} has the highest inflation at {top['inflation']:.1f}%."),
        ("Forecast", f"{info['final_model']} forecast uses data through {info['data']['end']}."),
    ]


def topbar(pages):
    target = st.session_state.pop("_goto", None)
    if target and target in pages:
        st.switch_page(pages[target])


def footer():
    from app.ui import tokens
    md(f'<div class="pp-foot-note">{html.escape(tokens.PSA_ATTRIBUTION)}</div>')
